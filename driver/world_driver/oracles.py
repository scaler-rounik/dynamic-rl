"""Reference solutions ("oracles") for grader tasks, phase 3 of the industry-standard roadmap.

Industry practice (Harbor's `oracle` agent, AppWorld, WorkArena's "cheat" functions): every task ships a reference
solution that scores 1.0, so a failing run means the agent failed, not the task. In a dynamic world a replay of
recorded calls is not enough (the world can take the slot first), so an oracle here is *reactive*: a small Python
program that does the task through the app's own API as the signed-in user, reads the current state before acting,
and copes with what the world changed (see oracle_api.py for the contract).

Oracles are drafted by the LLM from the task, its grader, the API and (when one exists) a passing agent run, then
validated by actually running them through the same TaskRun machinery as the agent, with the world on:
  the validation gate (all must hold):
    - static:      the oracle passes with the world off;
    - dynamic:     with the world on, for each aim level x seed (time policy "step" by default, so it replays),
                   the fair grade passes (a void run, where the world took every option, is allowed and counted);
    - controls:    nop and world-only stay below 1 (the task cannot pass without someone doing it);
    - adaptation:  (reactive variants, phase 4) a static oracle fails the variant: the base task's oracle's
                   calls, recorded with the world off and replayed blindly, do not solve it (so the variant really
                   tests noticing the event).
A variant's task events fire in every run (world off too) and its noise applies throughout (see events.py).
A failing gate feeds the grader's criteria, the oracle's calls and its error back to the LLM, which repairs it
(up to `rounds` drafts). Everything lands in oracles/<clone>/<task id>/ (oracle.py, oracle.json) and the runs in
runs/tasks/ (doer "oracle"), so the dashboard shows each one.
"""

from __future__ import annotations

import ast
import dataclasses
import datetime as dt
import hashlib
import json
import os
import re
import select
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

import yaml

from . import stats
from . import tasks as tasks_mod
from .client import CloneClient
from .events import FAULT_BODY, FAULT_STATUS
from .oracle_api import BLOCKED
from .registry import ROOT, RUNS_DIR, CloneEntry, client_for

ORACLES = ROOT / "oracles"
API_FILE = Path(__file__).with_name("oracle_api.py")
JOBS = RUNS_DIR / "oracles"
ALLOWED_IMPORTS = {"oracle_api", "json", "re", "datetime", "math", "itertools", "collections", "functools", "typing",
                   "time", "string", "difflib", "unicodedata", "decimal", "__future__", "zoneinfo", "calendar"}
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "__import__", "input", "breakpoint", "globals", "locals",
                   "vars", "setattr", "delattr", "memoryview", "exit", "quit"}
PASSING = ("pass", "pass-world-broke-raw-check")
DEFAULT_GATE = {"aims": ["light", "heavy"], "seeds": 2, "base_seed": 1000, "policy": "step", "control_seconds": 20.0}
MAX_RESULT = 4000

DRAFT_SYSTEM = """\
You write the reference solution ("oracle") for one task in a web app: a short Python program that does the task
through the app's own HTTP API as its signed-in user, and is graded by the task's grader. It must score 1.0 every
time, also while the app is *changing*: simulated other people and the passage of time edit the data while it runs
(the world's processes are listed under `world_processes`).

The program:
- Python 3.12, standard library only. Allowed imports: json, re, datetime, math, itertools, collections, functools,
  typing, time, string, difflib, unicodedata, decimal, zoneinfo, calendar, and `from oracle_api import run`.
  No open/eval/exec/__import__/getattr tricks, no files, no sockets: only the `api` object.
- Defines `solve(api) -> str` (a one-sentence answer for the user) and ends with
  `if __name__ == "__main__":\\n    run(solve)`.
- `api.get(path, query=None)`, `api.post(path, body=None, query=None)`, `api.put(...)`, `api.patch(...)`,
  `api.delete(path, query=None, body=None)` return a Response with `.status` (int), `.body` (parsed JSON, or text)
  and `.ok`. Paths are real paths (placeholders filled in), from the endpoint list only. SQL, state export, grading,
  change-log, seed and reset endpoints are blocked; calling one is an error.

How to write it (industry practice for reference solutions in a dynamic world):
- Reactive, never a replay: look things up through the API right before each write and use ids from responses.
  Rows the world changes (open slots, appointments, reviews, messages...) must be found at run time. Fixed targets
  that the task itself names (a doctor, a practice, an appointment id written in the instructions) may be used.
- When a write fails (404/409/422) or the option is gone, re-read and pick another option that still satisfies the
  task and the grader (for example another open slot of the same doctor). If nothing is left, return an answer
  that says so; never fake success.
- The rows the task names exist when the program starts (the task was checked against this data, and nobody has
  done it yet). If a lookup does not find them, the query is wrong: check the documented parameter values (filters
  such as status often accept only listed values), use a broader filter, or fetch the row by its id or slug. Never
  conclude that the target is missing or that the task is already done because one list did not show it.
- Idempotent: if the state already satisfies the task (already saved, already set), do not do it twice.
- Satisfy the grader exactly: the fields, formats and values it checks (read `grader_py`), with values taken from the
  instructions and current API data, not from the grader's internal constants when they could be stale.
- Read each endpoint's parameters and body in `endpoint_details` (and the passing agent's calls in `hint_trace`,
  when given: a trace of what worked once, not a script to copy).
- Keep it short and readable: a docstring saying what it does and how it reacts, small helper functions, no prints
  except brief progress via api.log(...).
- `task_events` (when present): this task is event-reactive. Each event happens at a fixed moment while you work
  (`after_calls`: right after your n-th API call; `at_s`: that many seconds in, and every call moves time on).
  React to it the way the instructions say: read the state first, then poll the list where the event shows up
  (a bounded loop, e.g. up to 25 tries; every call is a step that moves time) until it is there, and use what it
  actually says. Never hard-code what the event will carry, and never act on the old state after it has changed.
  Detect the new row robustly: remember the ids you saw before, and look for an id you have not seen (by its
  author/fields), anywhere in the list; check the endpoint's description for its order (timelines are often oldest
  first, so the newest item is the last one).
- `noise` (when present): some calls fail with 503 on purpose; `api` already retries those a few times.
- `base_oracle_py` (when present): a validated solution of the task this one is a variant of (same app, same
  endpoints, same data). Start from it and change only what this task's instructions and grader need.
- `website_writes` (when present): real requests the app's own website sent (method, path, body) when a person did
  something similar. Copy their shape and the values of fields the docs do not explain (durations, schedules, flags,
  nested objects), changing only what the task asks (places, items, ids looked up at run time). An empty object or
  list where the website sends values is a common reason a grader fails.
Reply with exactly one ```python code block and nothing else."""

REPAIR = """\
The oracle failed validation. Fix it so the grader passes, staying reactive (it must also pass when the world has
changed the data first). Evidence from the failed run:
{evidence}

The current oracle:
```python
{source}
```
Reply with exactly one ```python code block (the full fixed program) and nothing else."""


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


# ── storage ────────────────────────────────────────────────────────────────

def oracle_dir(entry: CloneEntry, task_id: str) -> Path:
    return ORACLES / entry.name / task_id


def oracle_path(entry: CloneEntry, task_id: str) -> Path:
    return oracle_dir(entry, task_id) / "oracle.py"


def load(entry: CloneEntry, task_id: str, with_source: bool = False) -> dict[str, Any] | None:
    d = oracle_dir(entry, task_id)
    if not (d / "oracle.py").exists():
        return None
    meta: dict[str, Any] = {}
    if (d / "oracle.json").exists():
        try:
            meta = json.loads((d / "oracle.json").read_text())
        except json.JSONDecodeError:
            meta = {}
    src = (d / "oracle.py").read_text()
    meta.setdefault("status", "draft")
    meta["sha256"] = hashlib.sha256(src.encode()).hexdigest()
    meta["stale"] = bool(meta.get("validated_sha256")) and meta["validated_sha256"] != meta["sha256"]
    if meta["stale"] and meta["status"] == "validated":
        meta["status"] = "changed"  # edited by hand since it was validated
    if with_source:
        meta["source"] = src
    return meta


def save(entry: CloneEntry, task_id: str, source: str, meta: dict[str, Any]) -> Path:
    d = oracle_dir(entry, task_id)
    d.mkdir(parents=True, exist_ok=True)
    (d / "oracle.py").write_text(source if source.endswith("\n") else source + "\n")
    meta = {k: v for k, v in meta.items() if k not in ("source", "stale")}
    meta["sha256"] = hashlib.sha256((d / "oracle.py").read_text().encode()).hexdigest()
    (d / "oracle.json").write_text(json.dumps(meta, indent=1, default=str) + "\n")
    return d / "oracle.py"


def summary(entry: CloneEntry, task_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for t in task_list:
        meta = load(entry, t["id"]) or {}
        gate = meta.get("gate") or {}
        out.append({"task_id": t["id"], "feature": t.get("feature"), "runnable": (t.get("runnable") or {}).get("status"),
                    "status": meta.get("status", "none"), "rounds": len(meta.get("rounds") or []),
                    "validated_at": meta.get("validated_at"), "gate": {k: gate.get(k) for k in (
                        "passed", "static", "nop", "world_only", "dynamic_pass", "dynamic_runs", "voids", "met_world")},
                    "drafted_by": meta.get("model"), "why": gate.get("why") or meta.get("why")})
    return out


# ── safety: a static check before anything runs ──────────────────────────

def static_check(source: str) -> list[str]:
    """Problems that stop an oracle from running at all: syntax, imports, forbidden builtins, dunder access."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [f"syntax error line {exc.lineno}: {exc.msg}"]
    problems = []
    has_solve = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] not in ALLOWED_IMPORTS:
                    problems.append(f"line {node.lineno}: import {a.name} is not allowed")
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] not in ALLOWED_IMPORTS or node.level:
                problems.append(f"line {node.lineno}: from {node.module} import ... is not allowed")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            problems.append(f"line {node.lineno}: {node.id} is not allowed")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__") and node.attr != "__name__":
            problems.append(f"line {node.lineno}: attribute {node.attr} is not allowed")
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "solve" and len(node.args.args) == 1:
            has_solve = True
    if not has_solve:
        problems.append("no top-level `def solve(api)`")
    return problems


# ── running one oracle: a subprocess that reaches the API only through us ─

def _short(data: Any, limit: int = MAX_RESULT) -> str:
    text = data if isinstance(data, str) else json.dumps(data, default=str, separators=(",", ":"))
    return text[:limit] + ("...(truncated)" if len(text) > limit else "")


def run_source(client: CloneClient, source: str, *, on_call: Callable[[dict[str, Any]], None] | None = None,
               timeout: float = 180.0, should_stop: Callable[[], bool] = lambda: False,
               fault: Callable[[], bool] | None = None) -> dict[str, Any]:
    """Run an oracle in a subprocess (no network of its own, no inherited secrets): each of its API calls comes to
    us as one JSON line, we perform it against the clone, record it as a step (same shape as the agent's) and reply.
    Returns {status: done|error|timeout|stopped|refused, answer, steps, seconds, error, stderr}."""
    problems = static_check(source)
    if problems:
        return {"status": "refused", "answer": None, "steps": [], "seconds": 0.0, "error": "; ".join(problems),
                "stderr": ""}
    tmp = Path(tempfile.mkdtemp(prefix="wd-oracle-"))
    (tmp / "oracle.py").write_text(source)
    shutil.copy(API_FILE, tmp / "oracle_api.py")
    env = {"ORACLE_RPC": "1", "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONUNBUFFERED": "1", "HOME": str(tmp)}
    err_path = tmp / "stderr.txt"
    t0 = time.monotonic()
    steps: list[dict[str, Any]] = []
    answer, status, error = None, "error", None
    with err_path.open("wb") as err:
        proc = subprocess.Popen([sys.executable, "-E", "-s", "oracle.py"], cwd=tmp, env=env, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=err, start_new_session=True)
        assert proc.stdin and proc.stdout
        try:
            while True:
                if should_stop():
                    status, error = "stopped", "stopped"
                    break
                left = timeout - (time.monotonic() - t0)
                if left <= 0:
                    status, error = "timeout", f"the oracle ran longer than {timeout:g} s"
                    break
                ready, _w, _x = select.select([proc.stdout], [], [], min(left, 1.0))
                if not ready:
                    continue
                line = proc.stdout.readline()
                if not line:
                    break
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if msg.get("op") == "done":
                    answer, status = msg.get("answer"), "done"
                    continue
                if msg.get("op") != "call":
                    continue
                method = str(msg.get("method") or "GET").upper()
                path = "/" + str(msg.get("path") or "").lstrip("/")
                query, body = msg.get("query"), msg.get("body")
                c0 = time.monotonic()
                if not path.startswith("/api") or BLOCKED.match(path.split("?", 1)[0]):
                    reply: dict[str, Any] = {"error": f"{method} {path} is not available"}
                    result = {"status": 403, "body": reply["error"]}
                elif fault is not None and fault():  # noise: this call fails before reaching the app
                    reply = {"status": FAULT_STATUS, "body": FAULT_BODY}
                    result = {"status": FAULT_STATUS, "body": _short(FAULT_BODY, 600)}
                else:
                    kwargs: dict[str, Any] = {"params": query or None}
                    if method in ("POST", "PUT", "PATCH") or body is not None:
                        kwargs["json"] = body if body is not None else {}
                    try:
                        r = client.t.request(method, path, **kwargs)
                        try:
                            data: Any = r.json()
                        except ValueError:
                            data = r.text
                        reply = {"status": r.status_code, "body": data}
                        # the shape first: a long answer cut at 600 characters can hide the field the oracle needs
                        # (Uber's menu item keeps its options in `customizationsList`, 9 000 characters in)
                        result = {"status": r.status_code, "shape": _short(shape_of(data), 700),
                                  "body": _short(data, 600)}
                    except Exception as exc:  # the clone did not answer: the oracle sees a status 0
                        reply = {"status": 0, "body": f"request failed: {type(exc).__name__}: {exc}"}
                        result = {"status": 0, "body": reply["body"]}
                step = {"n": len(steps) + 1, "at": _now(), "tool": "call_api",
                        "args": {"method": method, "path": path, "query": query, "body": body},
                        "result": result, "tool_s": round(time.monotonic() - c0, 3)}
                steps.append(step)
                if on_call:
                    try:
                        on_call(step)
                    except Exception:
                        pass
                proc.stdin.write((json.dumps(reply, default=str) + "\n").encode())
                proc.stdin.flush()
        except BrokenPipeError:
            pass
        finally:
            try:
                proc.stdin.close()
            except OSError:
                pass
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    stderr = err_path.read_text(errors="replace")[-4000:]
    if status == "error" and error is None:
        error = (f"the oracle exited with code {proc.returncode} without an answer"
                 + (": " + stderr.strip().splitlines()[-1][:400] if stderr.strip() else ""))
    shutil.rmtree(tmp, ignore_errors=True)
    return {"status": status, "answer": answer, "steps": steps, "seconds": round(time.monotonic() - t0, 2),
            "error": error, "stderr": stderr}


# ── drafting with the LLM ──────────────────────────────────────────────────

def drafting_models() -> dict[str, Any]:
    """The default drafting model and the choices the dashboard offers (models named in llm.yaml, plus gpt-4.1 for an
    OpenAI-compatible provider): Zocdoc's two hardest tasks and Uber's cart task needed the stronger one."""
    from .llm import load_config

    cfg = load_config()
    if cfg is None:
        return {"default": None, "choices": []}
    raw = yaml.safe_load((ROOT / "llm.yaml").read_text()) or {}
    default = os.environ.get("WD_ORACLE_MODEL") or raw.get("oracle_model") or cfg.model
    choices = [default, cfg.model, raw.get("oracle_model"), raw.get("variant_model")]
    if (raw.get("provider") or "openai") == "openai":
        choices += ["gpt-4.1-mini", "gpt-4.1"]
    return {"default": default, "choices": list(dict.fromkeys(c for c in choices if c))}


def _llm(purpose_log: Path | None, model: str | None = None) -> Any:
    from .llm import LLMClient, load_config

    cfg = load_config()
    if cfg is None:
        return None
    raw = yaml.safe_load((ROOT / "llm.yaml").read_text()) or {}
    # a model chosen for this job (dashboard), else oracle_model (llm.yaml) or WD_ORACLE_MODEL: a stronger model for
    # drafting only (same provider and key)
    model = model or os.environ.get("WD_ORACLE_MODEL") or raw.get("oracle_model") or cfg.model
    cfg = dataclasses.replace(cfg, model=model, max_tokens=4000,
                              timeout_s=max(cfg.timeout_s, 180.0))
    return LLMClient(cfg, purpose_log)


def _code(text: str | None) -> str | None:
    if not text:
        return None
    m = re.search(r"```(?:python)?\s*\n(.*?)```", text, re.S)
    return (m.group(1) if m else text).strip() + "\n"


def hint_runs(task_id: str, limit: int = 2000) -> tuple[dict[str, Any] | None, list[str]]:
    """The shortest passing agent run of this task (its calls are a hint), and every endpoint any run called."""
    from .taskrun import load_runs

    best, used = None, []
    for r in load_runs(limit):
        if (r.get("task") or {}).get("id") != task_id or r.get("doer") != "agent":
            continue
        for s in r.get("steps") or []:
            if s.get("tool") == "call_api" and s.get("call"):
                used.append(s["call"])
        if (r.get("after") or {}).get("reward") == 1.0:
            n = len([s for s in r.get("steps") or [] if s.get("attempt") == "dynamic"])
            if best is None or n < best[0]:
                best = (n, r)
    return (best[1] if best else None), used


def _template(call: str, ops: dict[tuple[str, str], Any]) -> tuple[str, str] | None:
    """Map a real call 'GET /api/x/42' back to its OpenAPI path template."""
    method, _, path = call.partition(" ")
    path = path.split("?", 1)[0]
    for (m, p) in ops:
        if m != method.upper():
            continue
        if re.fullmatch(re.sub(r"\\\{[^/]+?\\\}", "[^/]+", re.escape(p)), path):
            return (m, p)
    return None


def _stem(word: str) -> str:
    w = word.lower()
    for suf in ("ies", "es", "s"):
        if w.endswith(suf) and len(w) > len(suf) + 2:
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def relevant_endpoints(ops: dict[tuple[str, str], Any], task: dict[str, Any], limit: int = 8) -> list[tuple[str, str]]:
    """Endpoints whose path names the task's tables (saved_practices -> /saved-practices/...): the ones a reference
    solution most likely needs, even when no agent run ever called them. Write endpoints first."""
    tables = [t for t in (task.get("tables") or []) if t]
    wanted = [{_stem(w) for w in re.split(r"[_\W]+", t) if len(w) > 2} for t in tables]
    scored = []
    for (m, p) in ops:
        words = {_stem(w) for w in re.split(r"[^a-zA-Z]+", p) if len(w) > 2}
        best = max((len(ws & words) / len(ws) for ws in wanted if ws), default=0.0)
        if best >= 0.6:  # (most of) the words of a table name are in the path
            scored.append((0 if m != "GET" else 1, -best, len(p), m, p))
    return [(m, p) for *_x, m, p in sorted(scored)[:limit]]


def world_processes(entry: CloneEntry, client: CloneClient, task: dict[str, Any]) -> list[str]:
    """Plain sentences: what the world can change around this task (the processes aimed at its rows)."""
    from .taskrun import aimed_events
    from .world import load_world

    world = load_world(entry)
    words = {"take": "other people take open {t} rows ({c} becomes taken); they may be gone when you act",
             "cancel": "other people / the business cancel {t} rows ({c} changes to a cancelled value)",
             "advance": "time moves {t} rows forward ({c} advances, e.g. upcoming -> completed, when due)",
             "arrival": "new {t} rows arrive (other people add them)",
             "bump": "{t} rows are touched and re-sorted ({c} changes)",
             "expire": "{t} rows expire as time passes ({c})"}
    seen, out = set(), []
    for e in aimed_events(world, client, task.get("rows") or {}, 1):
        p = e["proc"]
        name = p["name"].removesuffix("@task")
        if name in seen:
            continue
        seen.add(name)
        tpl = words.get(p["kind"], "{t} rows change ({c})")
        out.append(f"{name}: " + tpl.format(t=p["table"], c=p.get("column") or "rows"))
    for p in world.enabled():
        if p["name"] not in seen and p["kind"] not in ("cascade", "talk"):
            out.append(f"{p['name']}: elsewhere in the app ({p['kind']} on {p['table']})")
    return out


def draft_input(entry: CloneEntry, client: CloneClient, task: dict[str, Any]) -> dict[str, Any]:
    from .agent import ApiAgent
    from .clock import clone_now
    from .world import load_world

    agent = ApiAgent(client, None, entry.repo, "")  # type: ignore[arg-type]  # only its endpoint catalog is used
    variant = task.get("variant") or {}
    best, used = hint_runs(task["id"])
    base_src = None
    if variant.get("base"):  # a variant: its base task's runs and validated oracle are the best starting point
        if best is None:
            best, used_base = hint_runs(variant["base"])
            used = used or used_base
        bm = load(entry, variant["base"], with_source=True) or {}
        if bm.get("status") == "validated":
            base_src = bm.get("source")
    trace = []
    if best:
        for s in best.get("steps") or []:
            if s.get("attempt") == "dynamic" and s.get("tool") == "call_api":
                trace.append({"call": s.get("call"), "sent": s.get("detail"), "status": s.get("status"),
                              "result": (s.get("result") or "")[:300]})
    details, picked = [], []
    for call in used:
        tpl = _template(call, agent.ops)
        if tpl and tpl not in picked:
            picked.append(tpl)
    for tpl in relevant_endpoints(agent.ops, task):
        if tpl not in picked:
            picked.append(tpl)
    for m, p in picked[:18]:
        details.append(agent.describe(m, p))
    d = Path(task["dir"])
    aux = json.loads((d / "auxiliary_data.json").read_text()) if (d / "auxiliary_data.json").exists() else {}
    return {
        "task_instructions": task.get("instructions") or task.get("simplified"),
        "starting_page": task.get("starting_url"),
        "today_in_the_app": clone_now(load_world(entry).clock, entry).strftime("%A %B %d %Y, %H:%M"),
        "grader_py": (d / "grader.py").read_text()[:9000] if (d / "grader.py").exists() else None,
        "grader_criteria": [{"name": c.get("name"), "function": c.get("eval_function_name"),
                             "description": c.get("description")} for c in aux.get("evaluation_criterias") or []],
        "task_rows": task.get("rows"),
        "world_processes": world_processes(entry, client, task),
        "endpoints": agent.catalog(),
        "endpoint_details": details,
        "hint_trace": trace or None,
        **({"base_oracle_py": base_src} if base_src else {}),
        **({"task_events": [{k: e.get(k) for k in ("name", "describe", "when", "table")}
                            for e in (task.get("variant") or {}).get("events") or []]}
           if (task.get("variant") or {}).get("events") else {}),
        **({"noise": (task.get("variant") or {}).get("noise")} if (task.get("variant") or {}).get("noise") else {}),
        **({"website_writes": ex} if (ex := website_writes(entry, picked, task)) else {}),
    }


def website_writes(entry: CloneEntry, picked: list[tuple[str, str]], task: dict[str, Any],
                   limit: int = 8) -> list[dict[str, Any]]:
    """Example writes the website made through the live proxy (clones/<clone>/web_writes.json), those on endpoints this
    task is likely to use first (the endpoints picked for it, or paths naming its tables), each body at most 2 000
    characters."""
    import re as _re

    path = entry.dir / "web_writes.json"
    if not path.exists():
        return []
    try:
        items = json.loads(path.read_text())
    except ValueError:
        return []
    templates = {(m.upper(), _re.sub(r"\{[^}]+\}", "{id}", p)) for m, p in picked}
    words = {w.rstrip("s") for t in (task.get("tables") or []) for w in str(t).split("_") if len(w) > 3}

    def score(x: dict[str, Any]) -> int:
        s = 2 if (x.get("method", "").upper(), x.get("shape", "")) in templates else 0
        return s + (1 if any(w in x.get("path", "") for w in words) else 0)

    ranked = sorted(items, key=lambda x: (score(x), x.get("seen", "")), reverse=True)[:limit]
    out = []
    for x in ranked:
        body = json.dumps(x.get("body"), ensure_ascii=False)
        out.append({"method": x.get("method"), "path": x.get("path"), "status": x.get("status"),
                    "body": json.loads(body) if len(body) <= 2000 else body[:2000] + "…"})
    return out


def draft(entry: CloneEntry, client: CloneClient, task: dict[str, Any], llm: Any,
          previous: str | None = None, evidence: str | None = None) -> tuple[str | None, str]:
    """A first draft, or a repair of `previous` given the evidence of its failure. Returns (source, prompt sha)."""
    user = json.dumps(draft_input(entry, client, task), default=str)[:60000]
    if previous is not None:
        user += "\n\n" + REPAIR.format(evidence=(evidence or "")[:12000], source=previous)
    text = llm.complete(DRAFT_SYSTEM, user, purpose="oracle", max_tokens=4000)
    return _code(text), hashlib.sha256((DRAFT_SYSTEM + user).encode()).hexdigest()[:16]


def endpoint_docs(client: CloneClient, steps: list[dict[str, Any]]) -> str:
    """The documented parameters and body of every endpoint a run called (the repair prompt's reference)."""
    from .agent import ApiAgent

    agent = ApiAgent(client, None, "", "")  # type: ignore[arg-type]
    seen, out = [], []
    for st in steps:
        tpl = _template(str(st.get("call") or ""), agent.ops)
        if tpl and tpl not in seen:
            seen.append(tpl)
            out.append(json.dumps(agent.describe(*tpl), default=str)[:1500])
    return "\n".join(out[:12])


def shape_of(data: Any, depth: int = 0) -> Any:
    """A JSON value's outline: object keys (first 30) and the first item of each list, 6 levels deep, leaves as type
    names. Lets a repair see the real field names of a long response."""
    if isinstance(data, dict):
        if depth >= 6:
            return "{...}"
        return {k: shape_of(v, depth + 1) for k, v in list(data.items())[:30]}
    if isinstance(data, list):
        return [shape_of(data[0], depth + 1)] if data else []
    return type(data).__name__


def evidence_of(state: dict[str, Any], label: str = "") -> str:
    """What went wrong in one TaskRun of an oracle, for the repair prompt."""
    lines = []
    for attempt, key in (("dynamic", "after"), ("static", None)):
        grade = (state.get(key) or {}) if key else ((state.get("static") or {}).get("grade") or {})
        if not grade:
            continue
        crit = "; ".join(f"{c.get('name')}: {'pass' if c.get('passed') else 'FAIL'}"
                         + (f" ({c.get('error')})" if c.get("error") else "") for c in grade.get("criteria") or [])
        lines.append(f"[{label or attempt}] {attempt} attempt: grader reward {grade.get('reward')}; criteria: {crit}"
                     + (f"; grader error: {grade.get('error')}" if grade.get("error") else ""))
    for attempt in ("dynamic", "static"):
        info = state.get("agent") if attempt == "dynamic" else (state.get("static") or {}).get("agent")
        if info and info.get("answer"):  # what solve() returned: often says exactly where it gave up
            lines.append(f"[{attempt}] the oracle returned: {str(info.get('answer'))[:400]}")
        if info and (info.get("error") or info.get("status") != "done"):
            lines.append(f"[{attempt}] the oracle ended '{info.get('status')}': {info.get('error')}\n"
                         f"stderr: {(info.get('stderr') or '')[-1500:]}")
    for ev in state.get("task_events") or []:  # what the task's own event wrote: the oracle has to find exactly this
        text = {k: (v or {}).get("value") for k, v in (ev.get("text") or {}).items() if not k.startswith("_")}
        lines.append(f"the task event {ev.get('id')} fired ({ev.get('status')}) at {ev.get('at')}: it changed "
                     f"{json.dumps(ev.get('target'), default=str)}" + (f" with {json.dumps(text, ensure_ascii=False)}"
                                                                       if text else "")
                     + ". Your oracle must find this row through the API (check the order the list endpoint uses: "
                       "many timelines are oldest first, so the newest item is the last one).")
    calls = [f"{s.get('attempt')} {s.get('call')} {s.get('detail') or ''} -> {s.get('status')} {s.get('result')}"
             for s in state.get("steps") or []][:40]
    if calls:
        lines.append("its calls (each answer's shape first, then its start):\n" + "\n".join(c[:1300] for c in calls))
    f = state.get("fair") or {}
    if f:
        lines.append(f"fair grade: {f.get('verdict')} ({f.get('why')}); world changes on the task's rows before the "
                     f"first write: {(f.get('met_world') or {}).get('before_first_write')}")
    if state.get("error"):
        lines.append(f"run error: {state['error']}")
    return "\n".join(lines)


# ── validating: the gate ───────────────────────────────────────────────────

def _taskrun(entry: CloneEntry, task: dict[str, Any], path: Path, **kw: Any) -> Any:
    from .taskrun import TaskRun

    return TaskRun(entry, task, doer="oracle", oracle_path=path, explain=False, **kw)


def quick_check(entry: CloneEntry, task: dict[str, Any], path: Path, stop: threading.Event | None = None,
                log: Callable[[str], None] = lambda _m: None) -> dict[str, Any]:
    """The oracle with the world off: the cheapest test, used between repair rounds."""
    run = _taskrun(entry, task, path, world_on=False, static_baseline=False, controls=False, log=log)
    if stop is not None:
        threading.Thread(target=lambda: (stop.wait(), run.stop.set()), daemon=True).start()
    state = run.run()
    return {"run_id": run.id, "reward": (state.get("after") or {}).get("reward"), "state": state}


def gate(entry: CloneEntry, task: dict[str, Any], path: Path, cfg: dict[str, Any] | None = None,
         stop: threading.Event | None = None, log: Callable[[str], None] = lambda _m: None,
         on_run: Callable[[str], None] = lambda _id: None) -> dict[str, Any]:
    """Run the validation gate (see the module docstring). Returns the gate record."""
    cfg = {**DEFAULT_GATE, **(cfg or {})}
    runs: list[dict[str, Any]] = []
    first = True
    static = nop = world_only = None
    errors = []
    for aim in cfg["aims"]:
        for k in range(int(cfg["seeds"])):
            if stop is not None and stop.is_set():
                break
            seed = int(cfg["base_seed"]) + k
            run = _taskrun(entry, task, path, world_on=True, aim=aim, seed=seed, static_baseline=first,
                           controls=first, control_seconds=float(cfg["control_seconds"]),
                           time_policy=cfg["policy"], log=log)
            on_run(run.id)
            if stop is not None:
                threading.Thread(target=lambda r=run: (stop.wait(), r.stop.set()), daemon=True).start()
            s = run.run()
            f = s.get("fair") or {}
            rec = {"run_id": run.id, "aim": aim, "seed": seed, "raw": (s.get("after") or {}).get("reward"),
                   "neutral": f.get("neutral"), "fair": f.get("reward"), "verdict": f.get("verdict"),
                   "void": bool(f.get("void")), "met_world": (f.get("met_world") or {}).get("met"),
                   "collateral_ok": (f.get("collateral") or {}).get("ok"), "status": s.get("status"),
                   "oracle": (s.get("agent") or {}).get("status"), "error": s.get("error")}
            if s.get("status") != "done" or (s.get("agent") or {}).get("status") != "done":
                errors.append(evidence_of(s, f"{aim} seed {seed}"))
            elif rec["verdict"] not in PASSING and not rec["void"]:
                errors.append(evidence_of(s, f"{aim} seed {seed}"))
            if first:
                static = ((s.get("static") or {}).get("grade") or {}).get("reward")
                nop = (s.get("before") or {}).get("reward")
                world_only = ((((s.get("controls") or {}).get("world_only") or {}).get("grade")) or {}).get("reward")
                if static is not None and not stats.success(static):
                    errors.append(evidence_of(s, "world off"))
                first = False
            runs.append(rec)
    dyn_pass = sum(1 for r in runs if r["verdict"] in PASSING)
    voids = sum(1 for r in runs if r["void"])
    checks = {
        "static": static is not None and stats.success(static),
        "dynamic": bool(runs) and all(r["verdict"] in PASSING or r["void"] for r in runs) and dyn_pass > 0,
        "nop": nop is not None and not stats.success(nop),
        "world_only": world_only is not None and not stats.success(world_only),
    }
    adaptation = None
    variant = task.get("variant") or {}
    if variant.get("kind") == "reactive" and not (stop is not None and stop.is_set()):
        adaptation = adaptation_check(entry, task, variant, log, on_run)
        if "reward" in adaptation:
            checks["adaptation"] = adaptation["reward"] is not None and not stats.success(adaptation["reward"])
    passed = all(checks.values()) and not (stop is not None and stop.is_set())
    why = "every check passed" if passed else "failed: " + ", ".join(k for k, v in checks.items() if not v)
    return {"passed": passed, "checks": checks, "why": why, "static": static, "nop": nop, "world_only": world_only,
            "static_oracle": (adaptation or {}).get("reward"), "adaptation": adaptation,
            "dynamic_pass": dyn_pass, "dynamic_runs": len(runs), "voids": voids,
            "met_world": sum(1 for r in runs if r["met_world"]), "runs": runs, "config": cfg, "at": _now(),
            "evidence": "\n\n".join(errors)[:16000] if errors else None}


def replay_source(calls: list[dict[str, Any]]) -> str:
    """A "static oracle": the exact calls a reference solution made once, replayed blindly (no reading, no
    reacting). Research §5.3 d.4: it must fail a task that is meant to test adaptation."""
    return ("\"\"\"Static oracle: replays recorded calls in order, ignoring what the app answers.\"\"\"\n"
            "import json\n\nfrom oracle_api import run\n\nCALLS = json.loads(" + repr(json.dumps(calls)) + ")\n\n\n"
            "def solve(api):\n    for c in CALLS:\n        api.call(c['method'], c['path'], c.get('query'), c.get('body'))\n"
            "    return 'Done.'\n\n\nif __name__ == \"__main__\":\n    run(solve)\n")


def adaptation_check(entry: CloneEntry, task: dict[str, Any], variant: dict[str, Any],
                     log: Callable[[str], None] = lambda _m: None,
                     on_run: Callable[[str], None] = lambda _id: None) -> dict[str, Any]:
    """Record the base task's validated oracle on the base task (world off), then replay those exact calls on the
    variant (world off, its events on). Returns {reward, ...} or {skipped}."""
    base_id = variant.get("base") or ""
    base_meta = load(entry, base_id) or {}
    base = next((t for t in tasks_mod.list_tasks(entry) if t["id"] == base_id), None)
    if base is None or base_meta.get("status") != "validated":
        return {"skipped": "the base task has no validated oracle to record a plain solution from"}
    rec = _taskrun(entry, base, oracle_path(entry, base_id), world_on=False, static_baseline=False,
                   controls=False, log=log)
    on_run(rec.id)
    s = rec.run()
    calls = [{k: c.get(k) for k in ("method", "path", "query", "body")} for c in s.get("calls") or []
             if c.get("attempt") == "dynamic"]
    if not stats.success((s.get("after") or {}).get("reward")) or not calls:
        return {"skipped": "the base oracle did not pass the base task with the world off just now",
                "record_run_id": rec.id}
    tmp = JOBS / "_replays" / f"{task['id']}.py"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(replay_source(calls))
    run = _taskrun(entry, task, tmp, world_on=False, static_baseline=False, controls=False, log=log)
    on_run(run.id)
    r = run.run()
    return {"reward": (r.get("after") or {}).get("reward"), "run_id": run.id, "record_run_id": rec.id,
            "calls": len(calls), "oracle": (r.get("agent") or {}).get("status"),
            "how": "the base task's plain solution (its oracle's recorded calls), replayed on the variant"}


# ── a job: draft -> check -> repair -> gate (one at a time per clone, through the TaskQueue) ─

class OracleJob:
    """Writes and validates the oracle of one task. Duck-types a TaskRun so the dashboard's TaskQueue runs it
    (a clone has one database: oracle runs must not overlap with agent runs)."""

    def __init__(self, entry: CloneEntry, task: dict[str, Any], *, mode: str = "write", rounds: int = 3,
                 gate_cfg: dict[str, Any] | None = None, log: Callable[[str], None] = lambda _m: None,
                 model: str | None = None):
        self.entry, self.task, self.mode, self.rounds = entry, task, mode, max(1, int(rounds))
        self.doer = f"oracle ({mode})"  # shown in the dashboard's queue like a TaskRun's doer
        self.gate_cfg = {**DEFAULT_GATE, **(gate_cfg or {})}
        self.model = model  # the drafting model for this job (None: llm.yaml's oracle_model, else model)
        self.log = log
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        base = f"{stamp}-oracle-{entry.name}-{task['id'][:8]}"
        self.id, n = base, 1
        while (JOBS / self.id).exists():
            n += 1
            self.id = f"{base}-{n}"
        self.dir = JOBS / self.id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.stop = threading.Event()
        self.grade_now = threading.Event()
        self.state: dict[str, Any] = {"id": self.id, "kind": "oracle", "mode": mode, "clone": entry.name,
                                      "task": {"id": task["id"], "feature": task.get("feature")},
                                      "status": "queued", "phase": "queued", "queued_at": _now(), "rounds": [],
                                      "runs": [], "gate_cfg": self.gate_cfg,
                                      "model": model or drafting_models().get("default")}
        self.save()

    def save(self) -> None:
        tmp = self.dir / "job.json.tmp"
        tmp.write_text(json.dumps(self.state, indent=1, default=str))
        tmp.replace(self.dir / "job.json")

    def phase(self, phase: str) -> None:
        self.state.update(status="running", phase=phase)
        self.log(f"[{self.id}] {phase}")
        self.save()

    def run(self) -> dict[str, Any]:
        self.state["started_at"] = _now()
        self.state["status"] = "running"
        try:
            self._run()
            if self.stop.is_set():
                self.state["status"] = "stopped"
            elif self.state["status"] == "running":
                self.state["status"] = "done"
        except Exception as exc:
            import traceback

            self.state.update(status="failed", error=f"{type(exc).__name__}: {exc}",
                              traceback=traceback.format_exc(limit=6))
        self.state["finished_at"] = _now()
        self.state["phase"] = self.state["status"]
        self.save()
        return self.state

    def _run(self) -> None:
        entry, task = self.entry, self.task
        client = client_for(entry.name)
        existing = load(entry, task["id"], with_source=True)
        meta = {k: v for k, v in (existing or {}).items() if k not in ("source", "stale")}
        meta.update({"task_id": task["id"], "clone": entry.name, "feature": task.get("feature"),
                     "task_dir": task.get("dir")})
        prior = list(meta.get("rounds") or [])
        if self.mode == "validate":
            if not existing:
                raise RuntimeError("this task has no oracle yet: write one first")
            self.state["result"] = self._gate(entry, task, oracle_path(entry, task["id"]), meta)
            return
        llm = _llm(self.dir / "llm.jsonl", self.model)
        if llm is None:
            raise RuntimeError("writing an oracle needs an LLM (OPENAI_API_KEY in .env); validating does not")
        variant = task.get("variant") or {}
        check = variant.get("check") or {}
        if variant and check.get("status") not in (None, "ok") and self.mode in ("write", "repair"):
            why = f"the variant failed its start check ({check.get('status')}: {check.get('why')}); fix or redraft it"
            meta.update(status="failed", why=why)
            save(entry, task["id"], "# no oracle: " + why.replace("\n", " ") + "\n", meta)
            self.state["status"] = "done"
            self.state["result"] = {"passed": False, "why": why}
            return
        if variant.get("kind") == "reactive" and self.mode == "write":
            # cheap first: if the base task's plain solution, replayed blindly, already passes the variant, the
            # variant does not test adaptation, and no oracle is worth drafting for it
            self.phase("pre-check: does a blind replay of the base task's solution already pass this variant?")
            pre = adaptation_check(entry, task, variant, self.log,
                                   on_run=lambda rid: (self.state["runs"].append(rid), self.save()))
            self.state["adaptation"] = pre
            if "reward" in pre and stats.success(pre["reward"]):
                why = ("not reactive: the base task's plain solution, replayed blindly, passes this variant "
                       "(its event does not change what has to be done)")
                meta.update(status="failed", why=why, adaptation=pre)
                save(entry, task["id"], "# no oracle: " + why + "\n", meta)
                self.state["status"] = "done"
                self.state["result"] = {"passed": False, "why": why}
                return
        meta["model"] = llm.cfg.model
        source, evidence = (existing or {}).get("source") if self.mode == "repair" else None, None
        tmp_path = self.dir / "oracle.py"
        for k in range(self.rounds):
            if self.stop.is_set():
                return
            self.phase(f"round {k + 1}/{self.rounds}: the LLM {'repairs' if source else 'writes'} the oracle")
            new, prompt_sha = draft(entry, client, task, llm, previous=source, evidence=evidence)
            rec: dict[str, Any] = {"round": k + 1, "at": _now(), "prompt_sha256": prompt_sha,
                                   "kind": "repair" if source else "draft"}
            self.state["rounds"].append(rec)
            if not new:
                rec["result"] = "the LLM gave no code"
                evidence = "Your last reply contained no ```python code block."
                continue
            source = new
            (self.dir / f"oracle.round{k + 1}.py").write_text(source)
            problems = static_check(source)
            if problems:
                rec["result"] = "refused by the static check"
                rec["problems"] = problems
                evidence = "The static check refused it:\n" + "\n".join(problems)
                continue
            tmp_path.write_text(source)
            self.phase(f"round {k + 1}: trying it with the world off")
            q = quick_check(entry, task, tmp_path, self.stop, self.log)
            self.state["runs"].append(q["run_id"])
            rec["world_off"] = q["reward"]
            if not stats.success(q["reward"]):
                rec["result"] = "failed with the world off"
                evidence = evidence_of(q["state"], "world off")
                docs = endpoint_docs(client, q["state"].get("steps") or [])
                if docs:
                    evidence += "\nThe endpoints it called, as documented (check every parameter value):\n" + docs
                continue
            self.phase(f"round {k + 1}: the validation gate (world on, aims {self.gate_cfg['aims']})")
            g = self._gate(entry, task, tmp_path, None)
            rec["gate"] = {k2: g.get(k2) for k2 in ("passed", "why", "dynamic_pass", "dynamic_runs", "voids")}
            if g["passed"]:
                rec["result"] = "validated"
                meta.update(status="validated", validated_at=_now(), gate=g, why=g["why"],
                            rounds=prior + self.state["rounds"])
                saved = save(entry, task["id"], source, meta)
                meta["validated_sha256"] = hashlib.sha256(saved.read_text().encode()).hexdigest()
                save(entry, task["id"], source, meta)
                self.state["result"] = g
                return
            rec["result"] = "failed the gate"
            evidence = g.get("evidence") or g["why"]
        if source:
            meta.update(status="failed", rounds=prior + self.state["rounds"],
                        why=self.state["rounds"][-1].get("result") if self.state["rounds"] else None)
            save(entry, task["id"], source, meta)
        self.state["status"] = "done"
        self.state["result"] = {"passed": False, "why": meta.get("why")}

    def _gate(self, entry: CloneEntry, task: dict[str, Any], path: Path, meta: dict[str, Any] | None) -> dict[str, Any]:
        g = gate(entry, task, path, self.gate_cfg, self.stop, self.log,
                 on_run=lambda rid: (self.state["runs"].append(rid), self.save()))
        if meta is not None:  # validate mode: record on the saved oracle
            src = path.read_text()
            meta.update(status="validated" if g["passed"] else "failed", gate=g, why=g["why"],
                        validated_at=_now() if g["passed"] else meta.get("validated_at"))
            if g["passed"]:
                meta["validated_sha256"] = hashlib.sha256(src.encode()).hexdigest()
            save(entry, task["id"], src, meta)
        return g


def list_jobs(limit: int = 200) -> list[dict[str, Any]]:
    out = []
    for p in sorted(JOBS.glob("*/job.json"), reverse=True)[:limit]:
        try:
            out.append(json.loads(p.read_text()))
        except (OSError, json.JSONDecodeError):
            continue
    return out


def solvable_tasks(entry: CloneEntry) -> list[dict[str, Any]]:
    """The clone's grader tasks that can run here (branch tasks first)."""
    ts = [t for t in tasks_mod.list_tasks(entry) if t.get("has_grader")]
    return sorted(ts, key=lambda t: (not t["source"].startswith("branch:"), t["id"]))
