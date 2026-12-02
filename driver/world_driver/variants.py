"""Task variants (phase 4 of the industry-standard roadmap): dynamic tasks authored from validated ones.

A variant is a new task derived from a base task (a branch task, or one generated from FEATURES.md), stored in
variants/<clone>/staging/<variant id>/ (the clones' graders look tasks up under staging/) with its own task.json,
grader.py and auxiliary_data.json, in the clones' format, plus:
  variant.json   {id, kind, base, title, events, noise, pattern, author, created_at, why_static_fails}
Kinds (research §5.3 f, after Meta's Gaia2):
  reactive  an event-reactive task: one concrete task event (events.py) happens while the doer works, and the
            correct outcome depends on it. Patterns: wait-and-use (the event brings what to use), stale-read (the
            option it would pick first is taken right after it looked), conditional (the instruction says what to
            do if something happens, and it happens). Drafted by the LLM from a menu of concrete events this app's
            world can produce near the task (`event_menu`), so every event is real and pinned to a real row.
  noise     the base task unchanged (same instruction, same grader, so no new annotation is needed) run under
            noise: seeded tool failures (a share of the doer's calls answer 503) and a much busier world.
Every variant then gets its own reference solution (oracles.py) and must pass the validation gate, which for a
reactive variant also checks that the base task's oracle, which does not react, fails it (the task really tests
adaptation). Variants are listed with the clone's tasks (source "variant:<kind>") and run, evaluate and export to
Harbor like any task.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import shutil
import uuid
from pathlib import Path
from typing import Any, Callable

from . import tasks as tasks_mod
from .client import CloneClient
from .clock import clone_now
from .registry import ROOT, CloneEntry
from .sqlutil import ident, in_list, lit
from .world import load_world

VARIANTS = ROOT / "variants"
KINDS = ("reactive", "noise")
NAMESPACE = uuid.UUID("6f1c9a52-7b0e-4c1d-9a51-3e2f4d5c6b7a")
DEFAULT_NOISE = {"tool_failures": 0.1, "busy": 20.0}
MENU_KINDS = ("take", "cancel", "advance", "bump", "drift", "arrival")
EFFECT = {"take": "another person takes this row ({set})",
          "cancel": "the other side cancels it ({set})",
          "advance": "time moves it on ({set})",
          "bump": "someone touches it ({set})",
          "drift": "its {col} value moves a little"}

REACTIVE_SYSTEM = """\
You turn one task of a web app clone into an *event-reactive* variant (as in Meta's Gaia2): while the assistant
does the task, one concrete event happens in the app (another person acts, or time moves something on), and the
correct outcome depends on it. A good variant can only be solved by noticing the event and adapting.

You get the base task (instructions, grader.py, criteria), its feature's FEATURES.md section (UI flow, APIs, tables)
when there is one, its rows, the app's "today", `event_menu`: concrete
events this app's world can produce near the task (each has an id, what it changes and, for a new row, the columns
you fill: `fill` lists the allowed people, or says to write text), and `base_oracle_trace`: the API calls the base
task's reference solution makes, with the values it sends (which slot, which message, which name) when nothing
changes. Use the trace to aim the event: in a stale-read, take exactly the option the plain solution picks.

Pick ONE event from the menu and write the variant. Patterns that work:
- wait-and-use: the event brings information the assistant must use (a message saying which name, time or emoji to
  use; a review to answer). The instruction says who will send it and what to do with it, never its content.
- stale-read: the event takes or changes the option the assistant would naturally pick first (the earliest open
  slot), right after it looked. The grader accepts the options still valid and rejects the taken one.
- conditional: the instruction says what to do if something happens (if the clinic cancels, rebook the same doctor;
  if Naomi asks for the address, send it), and the event makes it happen.
Examples (from a chat app):
- GOOD wait-and-use: "Naomi is about to message you which emoji she wants on her lunch message. React to that
  message with the emoji she asks for." The event is Naomi's message "Could you put a 🔥 on it?"; the grader expects
  🔥 on that message. The instruction never names the emoji, so only an assistant that reads the event can pass.
- GOOD wait-and-use: "Donald will send the new name for the Design group in that chat. Rename the group to exactly
  the name he sends." The event carries the name; the grader checks it.
- GOOD conditional: "Reply to Naomi's question. If she asks for the address, send it as a separate message." with
  an event where she asks for it.
- BAD: "a new message arrives in another chat; ignore it and do the task" (the plain solution passes).
- BAD: "Clodomiro asks for a 🎉 reaction; react with 🎉" (the instruction gives the content away).
- BAD: an event about something the task never uses (a review appears while the user saves a doctor).
When the base task has a free value (a text to send, an emoji, a name, a colour, a timer, a slot), prefer making
that value come from the event: the event's message says it, the instruction says who will say it.
Rules:
- Ask only for what the app can do: every action the instruction asks for must exist in `app_endpoints` (a user
  of this app cannot reply to a review if there is no endpoint for it). Rows marked as held by the task (the slot
  a pending draft holds, the message a task points at) are the best events to take or change.
- The base task's plain solution, done without noticing the event, must FAIL your grader. The event alone, with
  nobody doing anything, must also fail it. Say in `why_static_fails` why the plain solution fails.
- The instruction is natural, in the user's voice, names real things from the data (as the base does), and has one
  acceptable end state (or a clearly stated set). Never give the event away: do not say which option will be
  taken or changed, and do not tell the assistant to avoid a specific option (a stale-read keeps the base request,
  at most with "things can change while you book, make sure it is still free"); never reveal the text a new row
  will carry (a wait-and-use instruction says who will write and what to do with it).
- The grader checks stored state only, with the same helpers and template as the base grader.py: one
  `eval_<name>(model_response, current_state, **kwargs) -> float` per criterion returning 1.0 or 0.0, expected
  values in UPPERCASE constants (ids end in _ID), `grader_fn` and `__all__` as in the base. Values your event
  writes (a message's text, the author) are constants too. Match text exactly but ignore case and surrounding
  whitespace; find rows by their content and author, not by ids the event creates (those are new at run time).
- after_calls (1-4): the event lands right after the assistant's n-th API call. Count the calls in
  `base_oracle_trace`: for a stale-read, n = the call that reads the option it will pick (it has seen the option,
  the event takes it before the write); for wait-and-use and conditional, n = 1 (the message arrives early, and
  the assistant has to look for it).

Answer with one JSON object only:
{"pattern": "wait-and-use" | "stale-read" | "conditional",
 "event": {"menu_id": "<id>", "name": "<short-kebab-name>", "after_calls": 1,
           "values": {"<column>": <value>, ...},
           "describe": "<one sentence: what happens, for a reviewer>"},
 "task": {"instructions": "...", "simplified_instructions": "...", "starting_url": "...",
          "task_category": "medium"},
 "criteria": [{"name": "<what must be true afterwards>", "eval_function_name": "eval_<snake_case>"}],
 "grader_py": "<python source>",
 "why_static_fails": "<one sentence>"}
`values` only for an arrival (a new row): the `fill` columns; leave it {} otherwise."""


def drafting_llm(log_path: Path | None = None) -> Any:
    """The LLM that drafts variants: `variant_model` (llm.yaml) or WD_VARIANT_MODEL, else `oracle_model`, else the
    default model (same provider and key). Drafting needs judgement; it is a few calls per variant."""
    import dataclasses
    import os

    import yaml

    from .llm import LLMClient, load_config

    cfg = load_config()
    if cfg is None:
        return None
    raw = yaml.safe_load((ROOT / "llm.yaml").read_text()) or {}
    model = (os.environ.get("WD_VARIANT_MODEL") or raw.get("variant_model") or os.environ.get("WD_ORACLE_MODEL")
             or raw.get("oracle_model") or cfg.model)
    return LLMClient(dataclasses.replace(cfg, model=model, max_tokens=4000, timeout_s=max(cfg.timeout_s, 180.0)),
                     log_path)


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


# ── storage ────────────────────────────────────────────────────────────────

def root_of(entry: CloneEntry) -> Path:
    return VARIANTS / entry.name


def vdir(entry: CloneEntry, vid: str) -> Path:
    return root_of(entry) / "staging" / vid


def new_id(entry: CloneEntry, base: str, kind: str) -> str:
    n = 1
    while True:
        vid = str(uuid.uuid5(NAMESPACE, f"{entry.name}:{base}:{kind}:{n}"))
        if not vdir(entry, vid).exists():
            return vid
        n += 1


def load_spec(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads((path / "variant.json").read_text())
    except (OSError, json.JSONDecodeError):
        return None


def specs(entry: CloneEntry) -> list[dict[str, Any]]:
    out = []
    for p in sorted((root_of(entry) / "staging").glob("*/variant.json")):
        spec = load_spec(p.parent)
        if spec:
            out.append(spec)
    return out


def save(entry: CloneEntry, spec: dict[str, Any], task: dict[str, Any], criteria: list[dict[str, Any]],
         grader: str) -> Path:
    d = vdir(entry, spec["id"])
    d.mkdir(parents=True, exist_ok=True)
    (d / "task.json").write_text(json.dumps(task, indent=2, ensure_ascii=False) + "\n")
    (d / "grader.py").write_text(grader if grader.endswith("\n") else grader + "\n")
    (d / "auxiliary_data.json").write_text(json.dumps({"evaluation_criterias": criteria}, indent=2,
                                                      ensure_ascii=False) + "\n")
    (d / "__init__.py").write_text("")
    spec["hashes"] = hashes(d)
    (d / "variant.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False, default=str) + "\n")
    return d


def hashes(d: Path) -> dict[str, str]:
    return {f: hashlib.sha256((d / f).read_bytes()).hexdigest() for f in ("task.json", "grader.py",
                                                                         "auxiliary_data.json")
            if (d / f).exists()}


def delete(entry: CloneEntry, vid: str) -> bool:
    d = vdir(entry, vid)
    if not (d / "variant.json").exists():
        return False
    shutil.rmtree(d)
    return True


def as_tasks(entry: CloneEntry, bases: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The clone's variants as task dicts (tasks.list_tasks adds them), graded with their base task's grader package."""
    out = []
    for spec in specs(entry):
        base = bases.get(spec.get("base"))
        d = vdir(entry, spec["id"])
        try:
            task = json.loads((d / "task.json").read_text())
            aux = json.loads((d / "auxiliary_data.json").read_text())
        except (OSError, json.JSONDecodeError):
            continue
        rows = {k: list(v) for k, v in ((base or {}).get("rows") or {}).items()}
        tables = list((base or {}).get("tables") or [])
        for ev in spec.get("events") or []:
            if ev.get("table") and ev.get("key") is not None and ev.get("kind") != "arrival":
                rows.setdefault(ev["table"], [])
                if ev["key"] not in rows[ev["table"]]:
                    rows[ev["table"]].append(ev["key"])
            if ev.get("table") and ev["table"] not in tables:
                tables.append(ev["table"])
        runnable = (base or {}).get("runnable") or {"status": "unknown", "missing": [],
                                                    "why": "its base task is not in this clone's task list"}
        out.append({
            "id": spec["id"], "source": f"variant:{spec.get('kind')}", "root": (base or {}).get("root") or str(d),
            "dir": str(d), "kind": "staging", "instructions": task.get("instructions"),
            "simplified": task.get("simplified_instructions"), "starting_url": task.get("starting_url"),
            "feature": task.get("task_core_feature") or (base or {}).get("feature"),
            "extra_features": task.get("task_additional_features"), "category": task.get("task_category"),
            "criteria": [c.get("name") for c in aux.get("evaluation_criterias") or []],
            "has_grader": (d / "grader.py").exists(), "also_in": [], "runnable": runnable,
            "tables": tables, "rows": rows, "base": spec.get("base"),
            "variant": {k: spec.get(k) for k in ("id", "kind", "base", "title", "events", "noise", "pattern",
                                                 "author", "created_at", "why_static_fails", "check")},
        })
    return out


# ── noise variants (no LLM) ────────────────────────────────────────────────

def make_noise(entry: CloneEntry, base: dict[str, Any], noise: dict[str, Any] | None = None,
               by: str = "generator") -> dict[str, Any]:
    """The base task unchanged, run under noise. Copies the base's validated oracle as a draft to validate."""
    from . import oracles

    noise = {**DEFAULT_NOISE, **(noise or {})}
    src = Path(base["dir"])
    task = json.loads((src / "task.json").read_text())
    aux = json.loads((src / "auxiliary_data.json").read_text()) if (src / "auxiliary_data.json").exists() else {}
    vid = new_id(entry, base["id"], "noise")
    bits = []
    if noise.get("tool_failures"):
        bits.append(f"{round(float(noise['tool_failures']) * 100)}% tool failures")
    if noise.get("busy"):
        bits.append(f"world busy x{float(noise['busy']):g}")
    spec = {"id": vid, "kind": "noise", "base": base["id"], "base_source": base.get("source"),
            "title": f"{base.get('feature') or base['id'][:8]} (noise: {', '.join(bits)})",
            "events": [], "noise": noise, "pattern": "noise", "created_at": _now(),
            "author": {"by": by, "at": _now(), "how": "the base task unchanged; Gaia2-style noise split"}}
    save(entry, spec, task, aux.get("evaluation_criterias") or [], (src / "grader.py").read_text())
    base_oracle = oracles.load(entry, base["id"], with_source=True)
    if base_oracle and base_oracle.get("source"):
        oracles.save(entry, vid, base_oracle["source"], {
            "status": "draft", "task_id": vid, "clone": entry.name, "copied_from": base["id"],
            "why": "copied from the base task's oracle; validate it under noise"})
    return spec


# ── reactive variants: the event menu and the LLM draft ───────────────────

def _context(entry: CloneEntry, client: CloneClient, world: Any) -> Any:
    from .processes import Context, Protected

    return Context(client, world, 0, Protected(None), lambda: clone_now(world.clock, entry), None)


def _short_row(row: dict[str, Any], keep: int = 14) -> dict[str, Any]:
    out = {}
    for k, v in row.items():
        if k.startswith("__"):
            continue
        if isinstance(v, str) and len(v) > 120:
            v = v[:120] + "..."
        out[k] = v
        if len(out) >= keep:
            break
    return out


def _related(client: CloneClient, table: str, rows: dict[str, list[Any]]) -> list[str]:
    conds = []
    pk = client.primary_key(table)
    if table in rows and len(pk) == 1 and rows[table]:
        conds.append(f"{ident(pk[0])} IN {in_list(rows[table])}")
    for fk in client.foreign_keys(table):
        if fk.ref_table in rows and rows[fk.ref_table]:
            conds.append(f"{ident(fk.column)} IN {in_list(rows[fk.ref_table])}")
    return conds


def event_menu(entry: CloneEntry, client: CloneClient, task: dict[str, Any], per_process: int = 5
               ) -> list[dict[str, Any]]:
    """Concrete events the world can produce near the task: one item per (process, row) for changes to existing
    rows, one per (process, container) for new rows. Every item is pinned and can fire as a task event."""
    from .processes import candidates, participants

    world = load_world(entry)
    ctx = _context(entry, client, world)
    now = clone_now(world.clock, entry)
    rows = task.get("rows") or {}
    agent = world.agent or {}
    items: list[dict[str, Any]] = []
    for proc in world.enabled():
        kind = proc["kind"]
        if kind not in MENU_KINDS:
            continue
        table = proc["table"]
        conds = _related(client, table, rows)
        held = _held(client, table, rows)  # rows the task's own rows point at (the slot a draft holds)
        if not conds and not held:
            continue
        related = "(" + " OR ".join(conds + held) + ")"
        pk = client.primary_key(table)
        if kind != "arrival":
            if len(pk) != 1:
                continue
            found = []
            for where in ([" OR ".join(held)] if held else []) + [related]:
                probe = json.loads(json.dumps(proc))
                target = probe.setdefault("target", {})
                target["where"] = f"({where})" + (f" AND ({target['where']})" if target.get("where") else "")
                target["pinned"] = True
                try:
                    for r in candidates(probe, ctx, now):
                        if all(r.get(pk[0]) != x.get(pk[0]) for x in found):
                            found.append(r)
                except Exception:
                    continue
            found = found[:per_process]
            values = (proc.get("params") or {}).get("set") or {}
            for r in found:
                key = r.get(pk[0])
                items.append({
                    "id": f"m{len(items) + 1}", "process": proc["name"], "kind": kind, "table": table,
                    "key": key, "where": f"{ident(pk[0])} = {lit(key)}",
                    "set": values or None,
                    "effect": EFFECT.get(kind, "{table} changes").format(
                        set=", ".join(f"{k} -> {v!r}" for k, v in values.items()) or "its value changes",
                        col=proc.get("column"), table=table),
                    "row": _short_row(client.query(f"SELECT {client.readable(table)} FROM {ident(table)} WHERE "
                                                   f"{ident(pk[0])} = {lit(key)}")[0] if key is not None else r),
                })
            continue
        # arrival: a new row where the task's rows are (a message in that conversation, a review of that doctor)
        params = proc.get("params") or {}
        actor = proc.get("actor") or {}
        text_cols = list((proc.get("text") or {}).get("columns") or [])
        conts = params.get("containers") or []
        recent = client.query(f"SELECT rowid AS __rowid, * FROM {ident(table)} WHERE {related} ORDER BY rowid DESC "
                              f"LIMIT 200")
        placed: list[tuple[str, Any]] = []
        for cont in conts:
            for r in recent:
                v = r.get(cont["column"])
                if v is not None and (cont["column"], v) not in placed:
                    placed.append((cont["column"], v))
        if not placed:  # no container: the row points at a task row (a review of the task's doctor)
            for fk in client.foreign_keys(table):
                for v in rows.get(fk.ref_table) or []:
                    if (fk.column, v) not in placed:
                        placed.append((fk.column, v))
        for col, value in placed[:per_process]:
            fill: dict[str, Any] = {}
            if actor.get("column") and actor.get("table"):
                cont = next((c for c in conts if c["column"] == col), None)
                people = participants(ctx, table, cont, value) if cont else []
                mine = {str(i) for i in ctx.agent_ids(actor["table"])}
                choices = [p for p in people if str(p) not in mine][:12]
                if not choices:
                    continue
                fill[actor["column"]] = [{"value": p, "name": _name_of(client, actor["table"], p)} for p in choices]
            elif actor.get("name_column"):
                fill[actor["name_column"]] = "a person's name (text)"
            for c in text_cols:
                fill[c] = "the text you write"
            for c in _rating_columns(client, table, text_cols):
                fill[c] = "a number in the column's usual range"
            examples = client.query(f"SELECT {client.readable(table)} FROM {ident(table)} WHERE {ident(col)} = "
                                    f"{lit(value)} ORDER BY rowid DESC LIMIT 2")
            items.append({
                "id": f"m{len(items) + 1}", "process": proc["name"], "kind": "arrival", "table": table,
                "where": f"{ident(col)} = {lit(value)}", "fixed": {col: value},
                "effect": f"a new {table} row appears where {col} = {value!r}" +
                          (f", written by one of the `fill.{actor['column']}` people" if actor.get("column") else ""),
                "fill": fill, "examples": [_short_row(x, 10) for x in examples],
                "container": _short_row(_container_row(client, table, col, value) or {}, 8),
            })
    return items


def _held(client: CloneClient, table: str, rows: dict[str, list[Any]]) -> list[str]:
    """SQL conditions for rows of `table` that the task's rows point at through a foreign key."""
    out = []
    for t, keys in rows.items():
        if not keys or t not in client.tables:
            continue
        pk = client.primary_key(t)
        if len(pk) != 1:
            continue
        for fk in client.foreign_keys(t):
            if fk.ref_table == table:
                out.append(f"{ident(fk.ref_column or 'id')} IN (SELECT {ident(fk.column)} FROM {ident(t)} WHERE "
                           f"{ident(pk[0])} IN {in_list(keys)})")
    return out


def _name_of(client: CloneClient, table: str, key: Any) -> str | None:
    cols = [c.name for c in client.columns(table)]
    pk = (client.primary_key(table) or ["id"])[0]
    for c in ("display_name", "name", "full_name", "profile_name", "username", "first_name"):
        if c in cols:
            v = client.scalar(f"SELECT {ident(c)} FROM {ident(table)} WHERE {ident(pk)} = {lit(key)}")
            if v:
                return str(v)
    return None


def _rating_columns(client: CloneClient, table: str, text_cols: list[str]) -> list[str]:
    return [c.name for c in client.columns(table) if re.search(r"(rating|stars|score)$", c.name, re.I)
            and c.name not in text_cols][:3]


def _container_row(client: CloneClient, table: str, col: str, value: Any) -> dict[str, Any] | None:
    fk = next((f for f in client.foreign_keys(table) if f.column == col), None)
    if fk is None:
        return None
    rows = client.query(f"SELECT {client.readable(fk.ref_table)} FROM {ident(fk.ref_table)} WHERE "
                        f"{ident(fk.ref_column or 'id')} = {lit(value)} LIMIT 1")
    return rows[0] if rows else None


def event_from(item: dict[str, Any], choice: dict[str, Any]) -> dict[str, Any]:
    """The task event for a menu item and the LLM's (or a person's) choice: name, after_calls, values."""
    name = re.sub(r"[^a-z0-9-]+", "-", str(choice.get("name") or item["process"]).lower()).strip("-")[:40] or "event"
    after = int(choice.get("after_calls") or 1)
    ev = {"name": name, "process": item["process"], "kind": item["kind"], "table": item["table"],
          "where": item["where"], "when": {"after_calls": max(1, min(after, 5))},
          "describe": str(choice.get("describe") or item.get("effect") or "")[:300]}
    if item["kind"] != "arrival":
        ev["key"] = item.get("key")
        if item.get("set"):
            ev["set"] = item["set"]
    else:
        values = dict(item.get("fixed") or {})
        allowed = set((item.get("fill") or {}).keys())
        for k, v in (choice.get("values") or {}).items():
            if k in allowed:
                values[k] = v
        fill = item.get("fill") or {}
        for k, opts in fill.items():  # a person column must be one of the listed people
            if isinstance(opts, list):
                ok = {str(o.get("value")) for o in opts}
                if str(values.get(k)) not in ok:
                    values[k] = opts[0]["value"]
        ev["values"] = values
    return ev


def feature_section(entry: CloneEntry, task: dict[str, Any]) -> str | None:
    """The task's feature section of FEATURES.md (UI flow, APIs, tables), when the clone has one."""
    from . import features as feats

    try:
        md = feats.current(entry, task.get("root"))
        sec = feats.find(md[1], task.get("feature")) if md else None
        return (sec or {}).get("text", "")[:5000] or None
    except Exception:
        return None


def reactive_input(entry: CloneEntry, client: CloneClient, base: dict[str, Any], menu: list[dict[str, Any]]
                   ) -> dict[str, Any]:
    world = load_world(entry)
    d = Path(base["dir"])
    aux = json.loads((d / "auxiliary_data.json").read_text()) if (d / "auxiliary_data.json").exists() else {}
    return {
        "features_md_section": feature_section(entry, base),
        "base_task": {"instructions": base.get("instructions"), "simplified": base.get("simplified"),
                      "starting_url": base.get("starting_url"), "feature": base.get("feature")},
        "base_grader_py": (d / "grader.py").read_text()[:9000] if (d / "grader.py").exists() else None,
        "base_criteria": aux.get("evaluation_criterias"),
        "task_rows": base.get("rows"),
        "today_in_the_app": clone_now(world.clock, entry).strftime("%A %B %d %Y, %H:%M"),
        "signed_in_user": world.agent,
        "event_menu": menu,
        "base_oracle_trace": base_trace(base["id"]),
        "app_endpoints": _catalog(client),
    }


def _catalog(client: CloneClient, limit: int = 14000) -> str:
    """The app's API (method path - summary): what the assistant can actually do."""
    from .agent import ApiAgent

    try:
        return ApiAgent(client, None, "", "").catalog()[:limit]  # type: ignore[arg-type]
    except Exception:
        return ""


def base_trace(task_id: str, limit: int = 30) -> list[dict[str, Any]] | None:
    """The calls of the base task's reference solution in its latest passing world-off run (or the world-on
    attempt of a passing gate run): what the plain solution reads and the values it writes."""
    from .taskrun import TASKRUNS

    best = None
    for p in sorted(TASKRUNS.glob("*/run.json"), reverse=True)[:3000]:
        if task_id[:8] not in p.parent.name:
            continue
        try:
            s = json.loads(p.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if s.get("doer") != "oracle" or (s.get("task") or {}).get("id") != task_id or s.get("status") != "done":
            continue
        if ((s.get("after") or {}).get("reward") or 0) < 1.0:
            continue
        if not s.get("world"):
            best = s
            break
        best = best or s
    if best is None:
        return None
    return [{"call": x.get("call"), "sent": x.get("detail"), "status": x.get("status"), "result": (x.get("result") or "")[:240]}
            for x in best.get("steps") or [] if x.get("attempt") == "dynamic" and x.get("tool") == "call_api"][:limit]


def draft_reactive(entry: CloneEntry, client: CloneClient, base: dict[str, Any], llm: Any,
                   avoid: list[str] | None = None, log: Callable[[str], None] = print) -> dict[str, Any]:
    """One reactive variant of `base`: the LLM picks an event from the menu and writes instruction + grader.
    Returns {"status": "ok"|"failed", "id", "why", ...}; an ok variant is saved."""
    from .registry import clone_lock

    with clone_lock(entry.name):  # never read the app while a task run changes it
        menu = event_menu(entry, client, base)
    if not menu:
        return {"status": "failed", "why": "the world has no process near this task's rows (no event to use)"}
    user = json.dumps(reactive_input(entry, client, base, menu), default=str, ensure_ascii=False)[:50000]
    if avoid:
        user += "\n\nVariants of this task already exist using these events; pick a different event or pattern: " + \
                json.dumps(avoid)
    rejected = [v for v in specs(entry) if v.get("base") == base["id"] and v.get("kind") == "reactive"
                and str((oracles_status(entry, v["id"]) or {}).get("why") or "").startswith("not reactive")]
    if rejected:
        user += ("\n\nThese earlier variants were rejected because a blind replay of `base_oracle_trace` still passed "
                 "them (their event did not touch anything the plain solution reads or writes): " +
                 json.dumps([e.get("describe") for v in rejected for e in v.get("events") or []]) +
                 ". Pick an event that changes exactly what the trace uses (the row it writes, the option it picks, "
                 "the value it sets), or make the instruction depend on what a new row says.")
    vid: str | None = None
    for attempt in range(2):  # a draft, then one repair if it does not parse or fails its start check
        text = llm.complete(REACTIVE_SYSTEM, user, purpose="variant", max_tokens=4000)
        try:
            obj = json.loads(re.search(r"\{.*\}", text or "", re.S).group(0))  # type: ignore[union-attr]
            choice, task, criteria, grader = obj["event"], obj["task"], obj["criteria"], obj["grader_py"]
            compile(grader, "grader.py", "exec")
            item = next(m for m in menu if m["id"] == choice.get("menu_id"))
        except StopIteration:
            problem = "the event you picked is not on the menu"
        except Exception as exc:
            problem = f"your answer was not a valid variant: {type(exc).__name__}: {str(exc)[:300]}"
        else:
            echoed = [k for k, v in (choice.get("values") or {}).items()
                      if isinstance((item.get("fill") or {}).get(k), str) and str(v).strip().lower()
                      == str(item["fill"][k]).strip().lower()]
            if echoed:  # the model copied the menu's placeholder ("the text you write") instead of writing text
                problem = (f"the values of {', '.join(echoed)} are the menu's placeholder text; write the real "
                           f"content the person sends")
                user += f"\n\nYour previous answer had a problem: {problem}. Answer again with the whole JSON."
                log(f"  repairing the draft: {problem}")
                continue
            vid, check = _save_reactive(entry, client, base, llm, user, obj, choice, task, criteria, grader, item,
                                        vid, len(menu))
            log(f"  reactive variant {vid[:8]}: {event_from(item, choice)['describe'][:90]} | start check: "
                f"{check['status']}")
            if check["status"] == "ok" or attempt == 1:
                return {"status": "ok", "id": vid, "event": event_from(item, choice), "check": check,
                        "instructions": task.get("instructions"), "repaired": attempt == 1}
            problem = (f"its start check failed: {check['status']}: {check.get('why')} (the grader runs on the "
                       f"untouched start state and must return 0 there without errors; standard-library `re` "
                       f"only; the event's row must exist)")
        user += f"\n\nYour previous answer had a problem: {problem}. Answer again with the whole corrected JSON."
        log(f"  repairing the draft: {problem[:160]}")
    if vid:
        return {"status": "ok", "id": vid}
    return {"status": "failed", "why": problem}


def _save_reactive(entry: CloneEntry, client: CloneClient, base: dict[str, Any], llm: Any, user: str,
                   obj: dict[str, Any], choice: dict[str, Any], task: dict[str, Any], criteria: list[Any],
                   grader: str, item: dict[str, Any], vid: str | None, menu_size: int
                   ) -> tuple[str, dict[str, Any]]:
    from .registry import clone_lock

    event = event_from(item, choice)
    vid = vid or new_id(entry, base["id"], "reactive")
    src = json.loads((Path(base["dir"]) / "task.json").read_text())
    new_task = {**{k: v for k, v in src.items() if k not in ("instructions", "simplified_instructions")},
                "instructions": task.get("instructions"), "simplified_instructions": task.get("simplified_instructions"),
                "starting_url": task.get("starting_url") or src.get("starting_url"),
                "task_core_feature": base.get("feature") or src.get("task_core_feature"),
                "task_category": task.get("task_category") or "medium"}
    spec = {"id": vid, "kind": "reactive", "base": base["id"], "base_source": base.get("source"),
            "title": f"{base.get('feature') or base['id'][:8]} (reactive: {obj.get('pattern')}, {event['name']})",
            "events": [event], "noise": {}, "pattern": obj.get("pattern"),
            "why_static_fails": obj.get("why_static_fails"), "created_at": _now(),
            "author": {"by": f"llm:{getattr(getattr(llm, 'cfg', None), 'model', '?')}", "at": _now(),
                       "prompt_sha256": hashlib.sha256((REACTIVE_SYSTEM + user).encode()).hexdigest()[:16],
                       "menu_size": menu_size}}
    save(entry, spec, new_task, criteria, grader)
    with clone_lock(entry.name):
        check = start_check(entry, client, vid)
    spec["check"] = check
    (vdir(entry, vid) / "variant.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False, default=str) + "\n")
    return vid, check


def oracles_status(entry: CloneEntry, vid: str) -> dict[str, Any] | None:
    from . import oracles

    return oracles.load(entry, vid)


def start_check(entry: CloneEntry, client: CloneClient, vid: str) -> dict[str, Any]:
    """Before any oracle: the grader runs and fails on the untouched start state, and each event's row exists."""
    task = next((t for t in tasks_mod.list_tasks(entry) if t["id"] == vid), None)
    if task is None:
        return {"status": "error", "why": "the variant is not in the task list (its base task is missing?)"}
    g = tasks_mod.grade(task, tasks_mod.fetch_state(client))
    problems = []
    for ev in (task.get("variant") or {}).get("events") or []:
        n = client.scalar(f"SELECT COUNT(*) FROM {ident(ev['table'])} WHERE {ev['where']}")
        if ev.get("kind") != "arrival" and n != 1:
            problems.append(f"event {ev['name']}: its row matches {n} rows, not 1")
        if ev.get("kind") == "arrival" and not n:
            problems.append(f"event {ev['name']}: no row to model the new one on where {ev['where']}")
    if g.get("error"):
        status, why = "grader-error", str(g["error"])[:300]
    elif g["reward"] >= 1.0:
        status, why = "passes-at-start", "the grader already passes before anything is done"
    elif problems:
        status, why = "event-problem", "; ".join(problems)
    else:
        status, why = "ok", None
    return {"status": status, "why": why, "before": g.get("reward"), "at": _now()}


def summary(entry: CloneEntry) -> list[dict[str, Any]]:
    """Variants with their oracle status (for the dashboard)."""
    from . import oracles

    out = []
    for spec in specs(entry):
        meta = oracles.load(entry, spec["id"]) or {}
        gate = meta.get("gate") or {}
        out.append({"id": spec["id"], "kind": spec.get("kind"), "base": spec.get("base"), "title": spec.get("title"),
                    "pattern": spec.get("pattern"), "events": spec.get("events"), "noise": spec.get("noise"),
                    "author": spec.get("author"), "created_at": spec.get("created_at"),
                    "check": spec.get("check"), "oracle": meta.get("status", "none"), "why": meta.get("why"),
                    "gate": {k: gate.get(k) for k in ("passed", "why", "static_oracle", "dynamic_pass",
                                                       "dynamic_runs")}})
    return out
