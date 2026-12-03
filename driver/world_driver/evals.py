"""Evaluations: run tasks k times each, over seeds and aim levels, and report industry-standard statistics.

An evaluation queues tasks x aims x k task runs on one clone. Trial i of every task uses seed base_seed + i, so the
same trial meets the same world in every task (a paired design: tasks are compared on equal terms). The negative
controls (nop, world-only) run once per task and aim, in trial 1. Runs go through the normal task queue (one at a
time per clone) and keep their own pages; the evaluation only groups them.

Stored as runs/evals/<id>/eval.json (settings and run ids); the statistics are computed from the runs on read, so a
half-finished evaluation shows partial numbers. See stats.py for the measures.
"""

from __future__ import annotations

import datetime as dt
import json
import random
from pathlib import Path
from typing import Any

from . import stats
from .registry import RUNS_DIR, CloneEntry
from .taskrun import TASKRUNS, TaskRun

EVALS = RUNS_DIR / "evals"
ACTIVE = ("queued", "running", "waiting-for-person", "grading")
NO_RESULT = ("failed", "stopped", "interrupted")


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def create(entry: CloneEntry, tasks: list[dict[str, Any]], *, k: int = 5, aims: list[str] | None = None,
           busy: float = 6.0, base_seed: int | None = None, static_baseline: bool = True, controls: bool = True,
           control_seconds: float = 20.0, explain: bool = False, name: str = "", time_policy: str = "wall",
           step_seconds: float = 10.0, think_seconds: float = 5.0) -> tuple[dict[str, Any], list[TaskRun]]:
    """Make the evaluation and its task runs (not queued yet: the caller submits them in order)."""
    if not tasks:
        raise ValueError("pick at least one task")
    k = int(k)
    if not 1 <= k <= 20:
        raise ValueError("k must be between 1 and 20")
    aims = [a for a in (aims or ["light"]) if a in ("none", "light", "heavy", "all")] or ["light"]
    base_seed = int(base_seed) if base_seed not in (None, "") else random.randrange(1, 90000)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    eid = f"{stamp}-{entry.name}"
    n = 1
    while (EVALS / eid).exists():
        n += 1
        eid = f"{stamp}-{entry.name}-{n}"
    runs: list[TaskRun] = []
    items: list[dict[str, Any]] = []
    # trial-major order: every task gets its first run before any task gets a second, so partial results cover
    # all tasks early
    for trial in range(k):
        for aim in aims:
            for t in tasks:
                run = TaskRun(entry, t, doer="agent", world_on=True, aim=aim, busy=busy, seed=base_seed + trial,
                              static_baseline=static_baseline, explain=explain,
                              controls=controls and trial == 0, control_seconds=control_seconds,
                              eval_id=eid, trial=trial + 1, time_policy=time_policy, step_seconds=step_seconds,
                              think_seconds=think_seconds)
                runs.append(run)
                items.append({"run_id": run.id, "task_id": t["id"], "aim": aim, "trial": trial + 1,
                              "seed": base_seed + trial})
    ev = {"id": eid, "name": name or "", "clone": entry.name, "runs_on": getattr(entry, "runs_on", "mac"), "created_at": _now(), "k": k,
          "aims": aims,
          "busy": busy, "base_seed": base_seed, "static_baseline": static_baseline, "controls": controls,
          "control_seconds": control_seconds, "explain": explain, "time_policy": time_policy,
          "step_seconds": step_seconds, "think_seconds": think_seconds,
          "tasks": [{"id": t["id"], "feature": t.get("feature"), "source": t.get("source")} for t in tasks],
          "runs": items}
    (EVALS / eid).mkdir(parents=True, exist_ok=True)
    save(ev)
    return ev, runs


def save(ev: dict[str, Any]) -> None:
    d = EVALS / ev["id"]
    tmp = d / "eval.json.tmp"
    tmp.write_text(json.dumps(ev, indent=1))
    tmp.replace(d / "eval.json")


def load(eid: str) -> dict[str, Any]:
    p = EVALS / eid / "eval.json"
    if "/" in eid or not p.exists():
        raise KeyError(f"no evaluation {eid}")
    return json.loads(p.read_text())


def list_ids(limit: int = 100) -> list[str]:
    return [p.parent.name for p in sorted(EVALS.glob("*/eval.json"), reverse=True)[:limit]]


_cache: dict[str, tuple[float, dict[str, Any] | None]] = {}


def _run(run_id: str, live: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """A run's state: the live one from the queue, else run.json (cached by mtime; an evaluation reads many)."""
    if live and run_id in live:
        return live[run_id]
    p = TASKRUNS / run_id / "run.json"
    try:
        mtime = p.stat().st_mtime
    except OSError:
        return None
    hit = _cache.get(run_id)
    if hit and hit[0] == mtime:
        return hit[1]
    try:
        r = json.loads(p.read_text())
    except json.JSONDecodeError:
        return hit[1] if hit else None
    _cache[run_id] = (mtime, r)
    return r


def _llm_cost(run_ids: list[str], world_ids: list[str]) -> dict[str, Any]:
    from .metrics import _prices, _read_jsonl, _purpose

    prices = _prices()
    tot = {"calls": 0, "input": 0, "output": 0, "cost": 0.0, "by_purpose": {}}
    paths = [TASKRUNS / r / "llm.jsonl" for r in run_ids] + [RUNS_DIR / w / "llm.jsonl" for w in world_ids if w]
    for p in paths:
        if not p.exists():
            continue
        for r in _read_jsonl(p):
            u = r.get("usage") or {"input": (len(r.get("system") or "") + len(r.get("user") or "")) // 4,
                                   "output": len(r.get("response") or "") // 4}
            pin, pout = prices.get(r.get("model") or "", (0.0, 0.0))
            cost = u["input"] / 1e6 * pin + u["output"] / 1e6 * pout
            tot["calls"] += 1
            tot["input"] += u["input"]
            tot["output"] += u["output"]
            tot["cost"] += cost
            bp = tot["by_purpose"].setdefault(_purpose(r.get("purpose") or ""), {"calls": 0, "cost": 0.0})
            bp["calls"] += 1
            bp["cost"] += cost
    tot["cost"] = round(tot["cost"], 4)
    for v in tot["by_purpose"].values():
        v["cost"] = round(v["cost"], 4)
    return tot


def report(ev: dict[str, Any], live: dict[str, Any] | None = None, with_runs: bool = True) -> dict[str, Any]:
    """The evaluation with its statistics, from the current state of its runs."""
    k = ev["k"]
    runs = {it["run_id"]: _run(it["run_id"], live) for it in ev["runs"]}
    progress = {"total": len(ev["runs"]), "done": 0, "active": 0, "no_result": 0, "reasons": {}}
    trials: list[dict[str, Any]] = []
    for it in ev["runs"]:
        r = runs.get(it["run_id"]) or {}
        st = r.get("status") or "missing"
        why = no_result_reason(r)
        if why and st == "done":
            st = "no-result"  # older runs: the agent's LLM failed but the run was graded as a 0
        if st in ACTIVE:
            progress["active"] += 1
        elif st == "done":
            progress["done"] += 1
        else:
            progress["no_result"] += 1
            progress["reasons"][why or st] = progress["reasons"].get(why or st, 0) + 1
        rw = r.get("reward") or {}
        static_ok = ((r.get("static") or {}).get("agent") or {}).get("status") != "llm-error"
        trials.append({**it, "status": st, "phase": r.get("phase"), "verdict": r.get("verdict"),
                       "reward": rw.get("reward") if st == "done" else None,
                       "static": rw.get("goal_static") if st == "done" and static_ok else None,
                       "impact": (r.get("impact") or {}).get("level"),
                       "nop": rw.get("nop"), "world_only": rw.get("world_only"),
                       "fair": rw.get("fair_reward") if st == "done" else None,
                       "void": bool(rw.get("void")) if st == "done" else False,
                       "fair_on": "fair_reward" in rw, "met_world": rw.get("met_world"),
                       "no_collateral": rw.get("no_collateral"),
                       "agent_seconds": (r.get("agent") or {}).get("seconds"),
                       "agent_steps": (r.get("agent") or {}).get("steps"),
                       "error": r.get("error"), "world_run_id": r.get("world_run_id"),
                       "control_world_run_id": ((r.get("controls") or {}).get("world_only") or {}).get("world_run_id"),
                       "started_at": r.get("started_at"), "finished_at": r.get("finished_at")})
    feature = {t["id"]: t.get("feature") for t in ev["tasks"]}
    per_aim: dict[str, Any] = {}
    for aim in ev["aims"]:
        rows = []
        for t in ev["tasks"]:
            mine = [x for x in trials if x["task_id"] == t["id"] and x["aim"] == aim]
            dyn = stats.summarize([x["reward"] for x in mine], k)
            fair_runs = [x for x in mine if x["fair_on"]]
            fair = stats.summarize([x["fair"] for x in fair_runs if not x["void"]], k) if fair_runs else None
            if fair is not None:
                fair["voids"] = sum(1 for x in fair_runs if x["void"])
                fair["met_world"] = sum(1 for x in fair_runs if x["met_world"])
                fair["collateral"] = sum(1 for x in fair_runs if x["no_collateral"] == 0.0)
            sta = stats.summarize([x["static"] for x in mine], k) if ev["static_baseline"] else None
            ctl = next((x for x in mine if x["trial"] == 1), {})
            nop, wo = ctl.get("nop"), ctl.get("world_only")
            checked = [x for x in (nop, wo) if x is not None]
            valid = None if not checked else all(not stats.success(x) for x in checked)
            impact: dict[str, int] = {}
            for x in mine:
                if x["impact"]:
                    impact[x["impact"]] = impact.get(x["impact"], 0) + 1
            verdicts: dict[str, int] = {}
            for x in mine:
                if x["verdict"]:
                    verdicts[x["verdict"]] = verdicts.get(x["verdict"], 0) + 1
            rows.append({"task_id": t["id"], "feature": feature.get(t["id"]), "dynamic": dyn, "static": sta,
                         "fair": fair,
                         "world_effect": (sta["pass1"] - dyn["pass1"]) if sta and sta["pass1"] is not None
                         and dyn["pass1"] is not None else None,
                         "controls": {"nop": nop, "world_only": wo, "valid": valid}, "impact": impact,
                         "verdicts": verdicts,
                         "trials": [{"trial": x["trial"], "run_id": x["run_id"], "status": x["status"],
                                     "reward": x["reward"], "static": x["static"], "verdict": x["verdict"],
                                     "fair": x["fair"], "void": x["void"],
                                     "seed": x["seed"]} for x in sorted(mine, key=lambda y: y["trial"])]})
        dyn_all = stats.aggregate([r["dynamic"] for r in rows], k)
        sta_all = stats.aggregate([r["static"] for r in rows if r["static"]], k) if ev["static_baseline"] else None
        valid_rows = [r for r in rows if r["controls"]["valid"] is not False]
        fair_rows = [r["fair"] for r in rows if r["fair"]]
        fair_all = stats.aggregate(fair_rows, k) if fair_rows else None
        if fair_all is not None:
            fair_all["voids"] = sum(r["voids"] for r in fair_rows)
            fair_all["collateral"] = sum(r["collateral"] for r in fair_rows)
        per_aim[aim] = {
            "tasks": rows, "dynamic": dyn_all, "static": sta_all, "fair": fair_all,
            "dynamic_valid_only": stats.aggregate([r["dynamic"] for r in valid_rows], k),
            "world_effect": (sta_all["pass1"] - dyn_all["pass1"]) if sta_all and sta_all["pass1"] is not None
            and dyn_all["pass1"] is not None else None,
            "controls": {"checked": sum(1 for r in rows if r["controls"]["valid"] is not None),
                         "valid": sum(1 for r in rows if r["controls"]["valid"] is True),
                         "nop_passes": sum(1 for r in rows if stats.success(r["controls"]["nop"])),
                         "world_only_passes": sum(1 for r in rows if stats.success(r["controls"]["world_only"]))},
        }
    world_ids = [x["world_run_id"] for x in trials] + [x["control_world_run_id"] for x in trials]
    status = "running" if progress["active"] else "done" if progress["done"] else "stopped"
    out = {**{k2: v for k2, v in ev.items() if k2 != "runs"}, "status": status, "progress": progress,
           "per_aim": per_aim, "cost": _llm_cost([x["run_id"] for x in trials], [w for w in world_ids if w]),
           "started_at": min((x["started_at"] for x in trials if x["started_at"]), default=None),
           "finished_at": None if progress["active"] else max((x["finished_at"] for x in trials if x["finished_at"]),
                                                             default=None)}
    if with_runs:
        out["trials"] = trials
    return out


def no_result_reason(r: dict[str, Any]) -> str | None:
    """Why a run has no result (None = it has one): its LLM failed, it errored, or it was stopped."""
    if (r.get("agent") or {}).get("status") == "llm-error" or r.get("error_kind") == "llm":
        return "llm-error"
    st = r.get("status")
    if st in ("failed", "interrupted"):
        return "error" if st == "failed" else "interrupted"
    if st == "stopped":
        return "stopped"
    return None


def resume(ev: dict[str, Any], entry: CloneEntry, tasks: dict[str, dict[str, Any]],
           live: dict[str, Any] | None = None) -> list[TaskRun]:
    """New runs for the trials that have no result (same task, aim, trial and seed); eval.json points at them and
    keeps the old run ids under `replaced`. The caller queues them."""
    out: list[TaskRun] = []
    controls_done = {(it["task_id"], it["aim"]) for it in ev["runs"]
                     if it["trial"] == 1 and (_run(it["run_id"], live) or {}).get("status") == "done"
                     and not no_result_reason(_run(it["run_id"], live) or {})}
    for i, it in enumerate(ev["runs"]):
        r = _run(it["run_id"], live) or {}
        if r.get("status") in ACTIVE or (r.get("status") == "done" and not no_result_reason(r)):
            continue
        t = tasks.get(it["task_id"])
        if t is None:
            continue
        run = TaskRun(entry, t, doer="agent", world_on=True, aim=it["aim"], busy=ev["busy"], seed=it["seed"],
                      static_baseline=ev["static_baseline"], explain=ev["explain"],
                      controls=ev["controls"] and (it["task_id"], it["aim"]) not in controls_done,
                      control_seconds=ev["control_seconds"], eval_id=ev["id"], trial=it["trial"],
                      time_policy=ev.get("time_policy", "wall"), step_seconds=ev.get("step_seconds", 10.0),
                      think_seconds=ev.get("think_seconds", 5.0))
        ev["runs"][i] = {**it, "run_id": run.id, "replaced": (it.get("replaced") or []) + [it["run_id"]]}
        out.append(run)
    if out:
        ev.setdefault("resumed_at", []).append(_now())
        save(ev)
    return out


def summary(ev: dict[str, Any], live: dict[str, Any] | None = None) -> dict[str, Any]:
    """A short line for lists: progress and the headline numbers per aim."""
    rep = report(ev, live, with_runs=False)
    return {k: rep.get(k) for k in ("id", "name", "clone", "created_at", "k", "aims", "busy", "base_seed",
                                     "static_baseline", "controls", "status", "progress", "started_at", "finished_at",
                                     "time_policy")} \
        | {"tasks": len(ev["tasks"]), "cost": rep["cost"]["cost"],
           "headline": {a: {"pass1": v["dynamic"]["pass1"], "se": v["dynamic"]["se"],
                            "pass_hat_k": v["dynamic"]["pass_hat_k"], "pass_at_k": v["dynamic"]["pass_at_k"],
                            "static_pass1": (v["static"] or {}).get("pass1"), "valid": v["controls"]["valid"],
                            "fair_pass1": (v.get("fair") or {}).get("pass1"), "voids": (v.get("fair") or {}).get("voids"),
                            "checked": v["controls"]["checked"]} for a, v in rep["per_aim"].items()}}


def path_of(eid: str) -> Path:
    return EVALS / eid
