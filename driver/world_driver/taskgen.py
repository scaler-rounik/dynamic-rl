"""Generate grader tasks from a FEATURES.md, one per feature, in the clones' own format.

Each task is written to tasks/<repo>/generated/<set>/grader/staging/<task id>/ as task.json, grader.py and
auxiliary_data.json (graded with the compatible shim), plus check.json:
- the grader must compile and must NOT already pass on the current state (a task has to change something);
- the rows its target constants name are resolved in the database (they become the task's rows, which task runs
  aim the world at, and the impact is measured against).
The LLM sees the feature section, the tables it touches (columns + a few real rows, the agent's own rows first),
the app's "today", and one existing task of the clone as a format example when there is one.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import uuid
from pathlib import Path
from typing import Any, Callable

from . import features as feats
from . import tasks as tasks_mod
from .client import CloneClient
from .clock import clone_now
from .llm import LLMClient, load_config
from .protected import CONST, INT_LIT, STRING_LIT, _tables_for_word, _word
from .registry import CloneEntry
from .sqlutil import ident, lit
from .world import load_world

SYSTEM = """\
You write one RL grader task for a web app clone, from one feature section of its FEATURES.md.
The task is what a real user of the app would ask an assistant to do; the grader checks the app's stored state.
Use only real rows from the `tables` samples given (real ids, names, slugs). `example_task` shows the format only:
it was written for other data, so never reuse its ids, names or slugs. The target state must NOT already be true
now: the task has to change something. Keep it to this one feature.

Answer with one JSON object only:
{"task": {"instructions": "<natural request a user would type, naming real things from the data>",
          "simplified_instructions": "<the same with exact ids/slugs and the API call that does it>",
          "starting_url": "<the page path where a user would start>",
          "task_core_feature": "<the feature title, exactly>", "task_category": "easy"},
 "criteria": [{"name": "<what must be true afterwards>", "eval_function_name": "eval_<snake_case>"}],
 "grader_py": "<python source of grader.py>"}

grader.py rules (the clones' standard grader template):
- `from grader.utils import run_evaluation_criteria`; helpers `_unwrap_state(current_state)` (returns
  current_state["state"] when present) and `_rows(state, table)` (a list of row dicts).
- One `def eval_<name>(model_response, current_state, **kwargs) -> float` per criterion, each checking exactly one
  state change and returning 1.0 or 0.0. Put target ids in UPPERCASE constants ending in _ID (e.g.
  TARGET_PROVIDER_ID = 3523) so they can be checked against the database.
- End with `def grader_fn(model_response, current_state, **kwargs): return run_evaluation_criteria(
  model_response=model_response, current_state=current_state, eval_globals=globals(), **kwargs)` and
  `__all__ = ["grader_fn"]`.
"""


def _samples(client: CloneClient, table: str, agent: dict[str, Any] | None, n: int = 5) -> dict[str, Any]:
    cols = [c.name for c in client.columns(table)]
    where = ""
    if agent:
        for fk in client.foreign_keys(table):
            if fk.ref_table == agent.get("table"):
                where = f" WHERE {ident(fk.column)} = {lit(agent.get('id'))}"
                break
    rows = client.query(f"SELECT {client.readable(table)} FROM {ident(table)}{where} ORDER BY rowid DESC LIMIT {n}")
    if not rows and where:
        rows = client.query(f"SELECT {client.readable(table)} FROM {ident(table)} ORDER BY rowid DESC LIMIT {n}")
    trimmed = [{k: (v[:120] if isinstance(v, str) else v) for k, v in r.items()} for r in rows]
    return {"columns": cols, "rows": trimmed, "count": client.row_count(table)}


def _example(entry: CloneEntry) -> dict[str, str] | None:
    """The shortest existing task of the clone, as a format example."""
    best = None
    for t in tasks_mod.list_tasks(entry):
        if not t["source"].startswith("branch:"):
            continue
        g = Path(t["dir"]) / "grader.py"
        if g.exists() and (best is None or g.stat().st_size < best[0]):
            best = (g.stat().st_size, t)
    if not best:
        return None
    d = Path(best[1]["dir"])
    return {"task.json": (d / "task.json").read_text()[:2500], "grader.py": (d / "grader.py").read_text()[:4000]}


def _rows_named(client: CloneClient, grader: str) -> tuple[dict[str, list[Any]], list[str]]:
    """Resolve the grader's TARGET_*_ID constants to rows (and list the ones that match nothing)."""
    tables = client.tables
    rows: dict[str, list[Any]] = {}
    missing = []
    for name, rhs in CONST.findall(grader):
        word = _word(name)
        for value in [int(x) for x in INT_LIT.findall(rhs)] + [s for s in STRING_LIT.findall(rhs) if len(s) >= 4]:
            found = False
            for tb in _tables_for_word(word, tables):
                pk = client.primary_key(tb)
                cols = [pk[0]] if len(pk) == 1 else []
                cols += [c.name for c in client.columns(tb) if c.name in ("slug", "public_id", "external_id")]
                for col in cols:
                    if client.scalar(f"SELECT 1 FROM {ident(tb)} WHERE {ident(col)} = {lit(value)} LIMIT 1"):
                        key = client.scalar(f"SELECT {ident(pk[0])} FROM {ident(tb)} WHERE {ident(col)} = "
                                            f"{lit(value)} LIMIT 1") if pk else value
                        rows.setdefault(tb, []).append(key)
                        found = True
                        break
                if found:
                    break
            if not found and _tables_for_word(word, tables):
                missing.append(f"{word}={value}")
    return rows, missing


def _missing_slugs(client: CloneClient, text: str) -> list[str]:
    """Page slugs the task names (e.g. /doctor/<slug>) that no slug column in the database has."""
    from .protected import SLUG

    slug_cols = [(t, c.name) for t in client.tables for c in client.columns(t) if c.name == "slug" or
                 c.name.endswith("_slug")]
    out = []
    for slug in set(SLUG.findall(text)):
        if not any(client.scalar(f"SELECT 1 FROM {ident(t)} WHERE {ident(c)} = {lit(slug)} LIMIT 1")
                   for t, c in slug_cols):
            out.append(f"slug={slug}")
    return out


def generate(entry: CloneEntry, client: CloneClient, md_text: str, titles: list[str] | None, set_id: str,
             log: Callable[[str], None] = print) -> list[dict[str, Any]]:
    cfg = load_config()
    if cfg is None:
        raise RuntimeError("task generation needs an LLM key (OPENAI_API_KEY in .env)")
    base = tasks_mod.TASKS_DIR / entry.repo / "generated" / set_id
    llm = LLMClient(cfg, base / "llm.jsonl")
    world = load_world(entry)
    agent = world.agent
    today = clone_now(world.clock, entry).strftime("%A %B %d %Y, %H:%M")
    parsed = feats.parse(md_text)
    helpers = ""
    m = re.search(r"^## Grader Helpers.*?(?=^## )", md_text, re.S | re.M)
    if m:
        helpers = m.group(0)[:3000]
    example = _example(entry)
    wanted = {feats.norm(t) for t in titles} if titles else None
    out = []
    for f in parsed["features"]:
        if wanted is not None and feats.norm(f["title"]) not in wanted:
            continue
        tables = [t for t in f["tables"] if t in client.tables][:5]
        parents = [fk.ref_table for t in tables for fk in client.foreign_keys(t)
                   if fk.ref_table not in tables and fk.ref_table != (agent or {}).get("table")]
        tables += list(dict.fromkeys(parents))[:4]  # e.g. providers for saved_providers: real names to use
        user = json.dumps({"feature_section": f["text"][:6000], "grader_helpers_from_features_md": helpers,
                           "today_in_the_app": today, "signed_in_user": agent,
                           "tables": {t: _samples(client, t, agent) for t in tables},
                           "example_task": example}, default=str)[:30000]
        log(f"generating: {f['title']}")
        text = llm.complete(SYSTEM, user, purpose="taskgen", max_tokens=2500)
        result: dict[str, Any] = {"feature": f["title"], "status": "failed"}
        try:
            obj = json.loads(re.search(r"\{.*\}", text or "", re.S).group(0))
            task, criteria, grader = obj["task"], obj["criteria"], obj["grader_py"]
            compile(grader, "grader.py", "exec")
        except Exception as exc:
            result["why"] = f"the model's answer was not a valid task: {type(exc).__name__}: {str(exc)[:200]}"
            out.append(result)
            log(f"  failed: {result['why']}")
            continue
        task_id = str(uuid.UUID(int=uuid.uuid4().int))
        d = base / "grader" / "staging" / task_id
        d.mkdir(parents=True, exist_ok=True)
        task["task_core_feature"] = f["title"]
        task.setdefault("task_additional_features", "[]")
        (d / "task.json").write_text(json.dumps(task, indent=2) + "\n")
        (d / "grader.py").write_text(grader)
        (d / "auxiliary_data.json").write_text(json.dumps({"evaluation_criterias": criteria}, indent=2) + "\n")
        (d / "__init__.py").write_text("")
        rows, missing = _rows_named(client, grader)
        missing += _missing_slugs(client, json.dumps(task))
        probe = {"id": task_id, "source": f"generated:{set_id}", "root": str(base), "dir": str(d)}
        g = tasks_mod.grade(probe, tasks_mod.fetch_state(client))
        if g.get("error"):
            status, why = "grader-error", g["error"][:300]
        elif g["reward"] >= 1.0:
            status, why = "passes-at-start", "the grader already passes before anything is done"
        elif missing:
            status, why = "partial", "some target ids are not in the database"
        else:
            status, why = "ok", None
        check = {"status": status, "why": why, "missing": missing, "rows": rows, "before": g,
                 "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(), "feature": f["title"]}
        (d / "check.json").write_text(json.dumps(check, indent=2, default=str) + "\n")
        result.update(status=status, id=task_id, why=why, instructions=task.get("instructions"))
        log(f"  {status}: {task_id} {task.get('instructions', '')[:80]}")
        out.append(result)
    (base / "set.json").write_text(json.dumps({"set": set_id, "features_md_lines": parsed["lines"],
                                               "results": out}, indent=2) + "\n")
    return out
