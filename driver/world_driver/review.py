"""The review workflow (phase 4): author, independent solver, auditor, plus difficulty from real runs.

Industry practice (research §3, steps 4-6): Terminal-Bench 2.0 kept 89 of 229 submitted tasks after review;
Gaia2 has annotator A write a scenario, B and C solve it independently and D check consistency; SWE-bench Verified
used three annotators. Here every task (a branch task, a generated one, or a variant) moves through:

  1. author     who wrote it: the branch's own task authors, the FEATURES.md generator, or the variant drafter
                (LLM model, prompt hash, the event menu). Recorded, never edited.
  2. gate       its reference solution passes the validation gate (oracles.py): solvable in a moving world,
                not solvable by nobody or by the world alone, and for a reactive variant not by a blind replay.
  3. solver     an independent solve: the API agent (which never sees the oracle or the grader) or a person in the
                browser passed it fairly at least once. A task no independent solver passes is flagged: it may be
                broken, or just hard (the auditor decides, with the difficulty band).
  4. LLM audit  an automatic spec and cheat review: ambiguity, checks the instruction does not state, ways to pass
                without doing the task, an instruction that gives a task event away. Advice for the auditor.
  5. auditor    a person reads the instruction, grader, events, oracle and the evidence, and decides:
                approve, request changes, or reject (with notes). Only a person can approve.
Difficulty comes from evaluations (Terminal-Bench bands from the fair pass rate: easy >= 2/3, medium >= 1/3,
hard > 0, unsolved = 0); an unsolved task with a validated oracle is "hard but solvable", not broken.
Records live in reviews/<clone>/<task id>.json (committed); runs stay in runs/.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import threading
from pathlib import Path
from typing import Any

from . import evals as evals_mod
from . import oracles
from . import stats
from . import tasks as tasks_mod
from .registry import ROOT, CloneEntry

REVIEWS = ROOT / "reviews"
DECISIONS = ("approve", "changes", "reject")
STATUS_ORDER = ["draft", "awaiting-gate", "awaiting-solver", "awaiting-audit", "changes-requested", "rejected",
                "approved"]
PASSING = ("pass", "pass-world-broke-raw-check")

AUDIT_SYSTEM = """\
You audit one RL task for a web app clone before it goes into a benchmark (like Terminal-Bench's task review).
You get the instruction the assistant sees, the grader (python) and its criteria, and for a variant its task
events (things that happen in the app while the assistant works) and the base task it came from. The assistant sees
ONLY `instruction`: the grader, its criteria, the task events and their values are all hidden from it (events only
happen in the app while it works), so a value that appears in `task_events`, the criteria or the grader is not a leak (a leak is the instruction itself giving away what an event will
carry or change). Also check that an event's text is real content, not a placeholder.
Find problems that would make the task unfair or gameable:
- ambiguity: the instruction allows more than one reasonable end state, but the grader accepts only one;
- unstated-check: the grader checks something the instruction does not ask for (a value, a format, a field);
- cheat: a way to pass without doing what the user asked (e.g. a check that an unrelated write satisfies, or
  one that passes whatever the assistant does);
- leak: the instruction gives away what a task event will do or carry, so noticing the event is not needed;
- broken: the grader cannot pass, or the event cannot lead to a passing state;
- other.
Be concrete and brief. Do not invent problems: an empty list is a fine answer.
Answer with one JSON object only:
{"verdict": "ok" | "concerns" | "broken",
 "issues": [{"kind": "ambiguity" | "unstated-check" | "cheat" | "leak" | "broken" | "other", "text": "..."}],
 "summary": "<one or two sentences>"}"""


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def path_of(entry: CloneEntry, task_id: str) -> Path:
    return REVIEWS / entry.name / f"{task_id}.json"


def load(entry: CloneEntry, task_id: str) -> dict[str, Any]:
    p = path_of(entry, task_id)
    if p.exists():
        try:
            return json.loads(p.read_text())
        except json.JSONDecodeError:
            pass
    return {"task_id": task_id, "clone": entry.name, "audits": []}


def save(entry: CloneEntry, rec: dict[str, Any]) -> None:
    p = path_of(entry, rec["task_id"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rec, indent=1, ensure_ascii=False, default=str) + "\n")


# ── evidence from runs (cached: scanning thousands of run.json files is slow) ─

_lock = threading.Lock()
_index: dict[str, Any] = {"key": None, "by_task": {}}


def _runs_index() -> dict[str, list[dict[str, Any]]]:
    """task id -> independent solver runs (doer agent or human, done), newest first."""
    from .taskrun import TASKRUNS

    paths = sorted(TASKRUNS.glob("*/run.json"))
    key = (len(paths), max((p.stat().st_mtime for p in paths[-50:]), default=0.0))
    with _lock:
        if _index["key"] == key:
            return _index["by_task"]
        by_task: dict[str, list[dict[str, Any]]] = {}
        for p in paths:
            try:
                s = json.loads(p.read_text())
            except (OSError, json.JSONDecodeError):
                continue
            if s.get("doer") not in ("agent", "human") or s.get("status") != "done":
                continue
            tid = (s.get("task") or {}).get("id")
            if not tid:
                continue
            rw = s.get("reward") or {}
            fair = s.get("fair") or {}
            raw = (s.get("after") or {}).get("reward")
            passed = (fair.get("verdict") in PASSING) if fair else stats.success(raw)
            by_task.setdefault(tid, []).append({
                "run_id": s.get("id"), "doer": s.get("doer"), "world": s.get("world"), "eval_id": s.get("eval_id"),
                "passed": bool(passed), "void": bool(fair.get("void")), "raw": raw, "fair": rw.get("fair_reward"),
                "verdict": fair.get("verdict") or s.get("verdict"), "at": s.get("finished_at")})
        for v in by_task.values():
            v.sort(key=lambda r: str(r.get("at") or ""), reverse=True)
        _index.update(key=key, by_task=by_task)
        return by_task


_eval_cache: dict[str, dict[str, Any]] = {}


def difficulty_index(clone: str) -> dict[str, dict[str, Any]]:
    """task id -> difficulty from the newest finished evaluation that ran it (fair pass rate when graded fairly)."""
    out: dict[str, dict[str, Any]] = {}
    for eid in evals_mod.list_ids(500):  # newest first
        try:
            ev = evals_mod.load(eid)
        except Exception:
            continue
        if ev.get("clone") != clone:
            continue
        rep = _eval_cache.get(eid)
        if rep is None:
            rep = evals_mod.report(ev, with_runs=False)
            if rep.get("status") == "done":
                _eval_cache[eid] = rep
        for aim, block in (rep.get("per_aim") or {}).items():
            for row in block.get("tasks") or []:
                if row["task_id"] in out:
                    continue
                summ = row.get("fair") if row.get("fair") and row["fair"].get("n") else row.get("dynamic") or {}
                if not summ.get("n"):
                    continue
                out[row["task_id"]] = {"eval_id": eid, "aim": aim, "pass1": summ.get("pass1"), "n": summ.get("n"),
                                       "band": summ.get("band"), "by": "fair" if summ is row.get("fair") else "raw",
                                       "pass_hat_k": summ.get("pass_hat_k"), "k": ev.get("k")}
    return out


# ── status ─────────────────────────────────────────────────────────────────

def author_of(task: dict[str, Any]) -> dict[str, Any]:
    v = task.get("variant")
    if v:
        return {**(v.get("author") or {}), "kind": f"variant:{v.get('kind')}", "base": v.get("base")}
    src = task.get("source") or ""
    if src.startswith("branch:"):
        return {"by": "branch task authors", "kind": "branch", "source": src.split(":", 1)[1]}
    if src.startswith("generated:"):
        return {"by": "FEATURES.md generator (LLM)", "kind": "generated", "source": src.split(":", 1)[1]}
    return {"by": "unknown", "kind": src}


def status(entry: CloneEntry, task: dict[str, Any], rec: dict[str, Any] | None = None,
           diff: dict[str, Any] | None = None) -> dict[str, Any]:
    """The task's review stage, from its oracle, independent runs, LLM audit and human audits."""
    rec = rec if rec is not None else load(entry, task["id"])
    meta = oracles.load(entry, task["id"]) or {}
    gate_ok = meta.get("status") == "validated"
    runs = _runs_index().get(task["id"], [])
    solved = [r for r in runs if r["passed"]]
    audits = rec.get("audits") or []
    last = audits[-1] if audits else None
    if last and last.get("decision") == "reject":
        st = "rejected"
    elif last and last.get("decision") == "changes":
        st = "changes-requested"
    elif last and last.get("decision") == "approve":
        st = "approved"
    elif not meta:
        st = "draft"
    elif not gate_ok:
        st = "awaiting-gate"
    elif not solved:
        st = "awaiting-solver"
    else:
        st = "awaiting-audit"
    d = diff
    band = (d or {}).get("band")
    if band == "unsolved" and gate_ok:
        band = "hard (oracle only)"
    stale = bool(last and last.get("decision") == "approve" and last.get("hashes")
                 and last["hashes"] != content_hashes(entry, task))
    return {"status": "changes-since-approval" if stale else st, "stage": st, "author": author_of(task),
            "gate": {"passed": gate_ok, "oracle": meta.get("status", "none"),
                     "checks": (meta.get("gate") or {}).get("checks"), "why": (meta.get("gate") or {}).get("why"),
                     "validated_at": meta.get("validated_at")},
            "solver": {"runs": len(runs), "passes": len(solved), "by": sorted({r["doer"] for r in solved}),
                       "last_pass": solved[0]["run_id"] if solved else None},
            "llm_audit": rec.get("llm_audit"), "audits": audits, "difficulty": d,
            "band": band}


def content_hashes(entry: CloneEntry, task: dict[str, Any]) -> dict[str, str]:
    """What an approval covers: the instruction, the grader, the criteria, the variant's events, the oracle."""
    import hashlib

    d = Path(task["dir"])
    out = {}
    for f in ("task.json", "grader.py", "auxiliary_data.json", "variant.json"):
        if (d / f).exists():
            text = (d / f).read_text()
            if f == "variant.json":  # only what defines the task (not its own hash list or check stamps)
                try:
                    v = json.loads(text)
                    text = json.dumps({k: v.get(k) for k in ("kind", "base", "events", "noise")}, sort_keys=True)
                except json.JSONDecodeError:
                    pass
            out[f] = hashlib.sha256(text.encode()).hexdigest()
    meta = oracles.load(entry, task["id"]) or {}
    if meta.get("sha256"):
        out["oracle.py"] = meta["sha256"]
    return out


def board(entry: CloneEntry, tasks: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    tasks = tasks if tasks is not None else [t for t in tasks_mod.list_tasks(entry) if t.get("has_grader")]
    diffs = difficulty_index(entry.name)
    out = []
    for t in tasks:
        st = status(entry, t, diff=diffs.get(t["id"]))
        out.append({"task_id": t["id"], "feature": t.get("feature"), "source": t.get("source"),
                    "kind": (t.get("variant") or {}).get("kind") or "base", "base": t.get("base"),
                    "title": (t.get("variant") or {}).get("title") or t.get("feature"),
                    "runnable": (t.get("runnable") or {}).get("status"), **st,
                    "llm_audit": {k: (st.get("llm_audit") or {}).get(k) for k in ("verdict", "summary")}
                    if st.get("llm_audit") else None})
    return out


# ── actions ────────────────────────────────────────────────────────────────

def decide(entry: CloneEntry, task: dict[str, Any], decision: str, by: str, notes: str = "") -> dict[str, Any]:
    if decision not in DECISIONS:
        raise ValueError(f"decision must be one of {', '.join(DECISIONS)}")
    by = re.sub(r"\s+", " ", by or "").strip()[:60]
    if not by:
        raise ValueError("say who is deciding (a name or initials)")
    rec = load(entry, task["id"])
    rec.setdefault("audits", []).append({"by": by, "at": _now(), "decision": decision, "notes": (notes or "")[:4000],
                                         "hashes": content_hashes(entry, task)})
    save(entry, rec)
    return rec


def llm_audit(entry: CloneEntry, task: dict[str, Any], llm: Any) -> dict[str, Any]:
    d = Path(task["dir"])
    aux = json.loads((d / "auxiliary_data.json").read_text()) if (d / "auxiliary_data.json").exists() else {}
    v = task.get("variant") or {}
    user: dict[str, Any] = {
        "instruction": task.get("instructions"), "starting_page": task.get("starting_url"),
        "grader_py": (d / "grader.py").read_text()[:9000] if (d / "grader.py").exists() else None,
        "criteria": [c.get("name") for c in aux.get("evaluation_criterias") or []]}
    if v:
        user["variant_kind"] = v.get("kind")
        user["task_events"] = [{k: e.get(k) for k in ("describe", "when", "values", "set")} for e in v.get("events") or []]
        user["noise"] = v.get("noise") or None
        base = next((t for t in tasks_mod.list_tasks(entry) if t["id"] == v.get("base")), None)
        if base:
            user["base_instruction"] = base.get("instructions")
    text = llm.complete(AUDIT_SYSTEM, json.dumps(user, ensure_ascii=False, default=str)[:30000], purpose="audit",
                        max_tokens=1200)
    try:
        obj = json.loads(re.search(r"\{.*\}", text or "", re.S).group(0))  # type: ignore[union-attr]
        res = {"verdict": obj.get("verdict") if obj.get("verdict") in ("ok", "concerns", "broken") else "concerns",
               "issues": [{"kind": str(i.get("kind") or "other"), "text": str(i.get("text") or "")[:600]}
                          for i in (obj.get("issues") or [])][:12],
               "summary": str(obj.get("summary") or "")[:600]}
    except Exception as exc:
        res = {"verdict": None, "issues": [], "summary": f"the LLM's answer could not be read ({type(exc).__name__})"}
    res.update(at=_now(), model=getattr(getattr(llm, "cfg", None), "model", None),
               hashes=content_hashes(entry, task))
    rec = load(entry, task["id"])
    rec["llm_audit"] = res
    save(entry, rec)
    return res
