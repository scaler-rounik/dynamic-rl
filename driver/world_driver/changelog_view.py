"""Read-only views of the change log and the files behind every grade, for the dashboard (full transparency).

Nothing here writes: it reads what task runs, world runs and Harbor trials already saved, or the running app's own
`dbchangelog` table through its SQL endpoint.

- run_changes:    one attempt's change-log rows (changes-<attempt>.jsonl) with who made each one, what changed,
                  the world event behind each world row, and how the neutral grade treated it (undone / kept)
- run_files:      the files of a task run and of its world runs, readable from the dashboard
- live_changelog: the running app's dbchangelog, newest first, filtered
- trial_view:     one Harbor trial's evidence (grading.json, report.json, fair.json, neutral.json, changes.jsonl)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import fairgrade
from .client import CHANGELOG, Change, CloneClient
from .events import is_event
from .sqlutil import lit

ATTEMPTS = ("dynamic", "static", "world-only")
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@-]{0,200}$")
TEXT_MAX = 25 * 1024 * 1024  # files bigger than this are listed, not opened inline


def who(author: str | None) -> str:
    """world (another person or time), event (a task event, part of the task), or agent (whoever did the task:
    the API agent, the oracle or a person; the clone's triggers label them all "System Trigger")."""
    if is_event(author):
        return "event"
    return "world" if str(author or "").startswith("world:") else "agent"


def diff(op: str, old: dict[str, Any] | None, new: dict[str, Any] | None) -> dict[str, Any]:
    """What changed: UPDATE -> {column: [old, new]} for the columns that changed; INSERT -> the new row;
    DELETE -> the deleted row."""
    if op == "UPDATE":
        o, n = old or {}, new or {}
        return {k: [o.get(k), n.get(k)] for k in sorted(set(o) | set(n)) if o.get(k) != n.get(k)}
    return dict((new if op == "INSERT" else old) or {})


def _load_jsonl(p: Path, limit: int | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not p.exists():
        return out
    with p.open() as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
            if limit is not None and len(out) >= limit:
                break
    return out


def event_index(world_run_dir: Path | None) -> dict[int, dict[str, Any]]:
    """change-log id -> the world event that wrote it (process, event id, actor, virtual time, status)."""
    out: dict[int, dict[str, Any]] = {}
    if world_run_dir is None:
        return out
    for e in _load_jsonl(world_run_dir / "events.jsonl"):
        for c in e.get("changes") or []:
            if isinstance(c.get("id"), int):
                out[c["id"]] = {"process": e.get("process"), "event": e.get("id"), "actor": e.get("actor"),
                                "at": e.get("at"), "kind": e.get("kind")}
    return out


def world_run_ids(state: dict[str, Any]) -> dict[str, str | None]:
    """The world run behind each attempt of a task run."""
    return {"dynamic": state.get("world_run_id"),
            "static": (state.get("static") or {}).get("world_run_id"),
            "world-only": ((state.get("controls") or {}).get("world_only") or {}).get("world_run_id")}


def _as_change(r: dict[str, Any]) -> Change:
    return Change(id=int(r["id"]), table=r.get("table") or "", op=r.get("op") or "", rowid=r.get("rowid"),
                  old=r.get("old"), new=r.get("new"), author=r.get("author") or "", change_id="")


def neutral_marks(state: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """How the neutral grade treated each world row of the main attempt: {"source", "undone": [ids],
    "kept": {world id: later id}}. Recorded ids when the run saved them; otherwise recomputed with the same rule
    (fairgrade.neutral_plan) from the same rows. None when no neutral grade was attempted."""
    n = state.get("neutral")
    if not n:
        return {"source": None, "undone": [], "kept": {}}
    if "undone_ids" in n:
        return {"source": "recorded", "undone": list(n.get("undone_ids") or []),
                "kept": {str(k["world"]): k["by"] for k in n.get("kept_ids") or []}}
    to_undo, kept = fairgrade.neutral_plan([_as_change(r) for r in rows])
    return {"source": "recomputed", "undone": [c.id for c in to_undo], "kept": {str(c.id): by for c, by in kept}}


def run_changes(run_dir: Path, runs_dir: Path, state: dict[str, Any], attempt: str = "dynamic") -> dict[str, Any]:
    if attempt not in ATTEMPTS:
        raise ValueError(f"attempt must be one of {', '.join(ATTEMPTS)}")
    available = [a for a in ATTEMPTS if (run_dir / f"changes-{a}.jsonl").exists()]
    raw = _load_jsonl(run_dir / f"changes-{attempt}.jsonl")
    wr = world_run_ids(state).get(attempt)
    events = event_index(runs_dir / wr if wr and SAFE_NAME.match(wr) else None)
    marks = neutral_marks(state, raw) if attempt == "dynamic" else {"source": None, "undone": [], "kept": {}}
    undone = set(marks["undone"])
    rows = []
    for r in raw:
        w = who(r.get("author"))
        rid = int(r["id"])
        neutral = None
        if w == "world" and marks["source"]:
            neutral = ("kept" if str(rid) in marks["kept"] else "undone" if rid in undone else "not undone")
        rows.append({"id": rid, "author": r.get("author"), "who": w, "table": r.get("table"), "op": r.get("op"),
                     "rowid": r.get("rowid"), "changed": diff(r.get("op") or "", r.get("old"), r.get("new")),
                     "old": r.get("old"), "new": r.get("new"), "event": events.get(rid), "neutral": neutral,
                     "kept_by": marks["kept"].get(str(rid))})
    counts = {k: sum(1 for x in rows if x["who"] == k) for k in ("agent", "world", "event")}
    return {"attempt": attempt, "available": available, "world_run_id": wr, "rows": rows, "counts": counts,
            "tables": sorted({x["table"] for x in rows if x["table"]}), "neutral_source": marks["source"],
            "undone": len([x for x in rows if x["neutral"] == "undone"]),
            "kept": len([x for x in rows if x["neutral"] == "kept"])}


def _file_row(p: Path, group: str, url: str) -> dict[str, Any]:
    size = p.stat().st_size
    return {"group": group, "name": p.name, "size": size, "url": url, "inline": size <= TEXT_MAX}


def run_files(run_dir: Path, runs_dir: Path, state: dict[str, Any]) -> list[dict[str, Any]]:
    rid = run_dir.name
    out = [_file_row(p, "task run", f"/api/runs/{rid}/files/{p.name}")
           for p in sorted(run_dir.iterdir()) if p.is_file()]
    for attempt, wr in world_run_ids(state).items():
        if not wr or not SAFE_NAME.match(wr) or not (runs_dir / wr).is_dir():
            continue
        out += [_file_row(p, f"world run ({attempt})", f"/api/world-runs/{wr}/files/{p.name}")
                for p in sorted((runs_dir / wr).iterdir()) if p.is_file()]
    return out


def safe_file(base: Path, name: str) -> Path:
    """A file directly inside `base` (no paths, no hidden files)."""
    if not SAFE_NAME.match(name):
        raise KeyError(f"no file {name}")
    p = base / name
    if not p.is_file() or p.resolve().parent != base.resolve():
        raise KeyError(f"no file {name}")
    return p


# ── the running app's change log ───────────────────────────────────────────

WHO_SQL = {"world": "author LIKE 'world:%' AND author NOT LIKE 'world:event:%'",
           "event": "author LIKE 'world:event:%'", "agent": "author NOT LIKE 'world:%'"}


def live_changelog(client: CloneClient, *, who_: str = "", table: str = "", before: int | None = None,
                   after: int | None = None, q: str = "", limit: int = 200) -> dict[str, Any]:
    where = []
    if who_:
        if who_ not in WHO_SQL:
            raise ValueError("who must be world, event or agent")
        where.append(WHO_SQL[who_])
    if table:
        where.append(f"json_extract(details, '$.table') = {lit(table)}")
    if before is not None:
        where.append(f"id < {int(before)}")
    if after is not None:
        where.append(f"id > {int(after)}")
    if q:
        where.append(f"(author LIKE {lit('%' + q + '%')} OR details LIKE {lit('%' + q + '%')})")
    cond = (" WHERE " + " AND ".join(where)) if where else ""
    limit = max(1, min(int(limit), 1000))
    rows = client.query(f"SELECT id, change_id, author, date_executed, details FROM {CHANGELOG}{cond} "
                        f"ORDER BY id DESC LIMIT {limit + 1}")
    more = len(rows) > limit
    out = []
    for r in rows[:limit]:
        c = Change.from_row(r)
        out.append({"id": c.id, "change_id": c.change_id, "author": c.author, "who": who(c.author),
                    "at": r.get("date_executed"), "table": c.table, "op": c.op, "rowid": c.rowid,
                    "changed": diff(c.op, c.old, c.new), "details": c.raw_details})
    counts = {k: 0 for k in ("agent", "world", "event")}
    for r in client.query(f"SELECT CASE WHEN author LIKE 'world:event:%' THEN 'event' WHEN author LIKE 'world:%' "
                          f"THEN 'world' ELSE 'agent' END AS w, COUNT(*) AS n FROM {CHANGELOG} GROUP BY w"):
        counts[r["w"]] = int(r["n"])
    tables = [r["t"] for r in client.query(f"SELECT DISTINCT json_extract(details, '$.table') AS t FROM {CHANGELOG} "
                                           "ORDER BY t") if r.get("t")]
    return {"rows": out, "more": more, "counts": counts, "total": sum(counts.values()), "tables": tables,
            "max_id": client.marker()}


# ── one Harbor trial ───────────────────────────────────────────────────────

def _json(p: Path) -> Any:
    try:
        return json.loads(p.read_text()) if p.exists() else None
    except (OSError, json.JSONDecodeError):
        return None


def trial_view(jobs_dir: Path, job: str, trial: str) -> dict[str, Any]:
    if not SAFE_NAME.match(job) or not SAFE_NAME.match(trial):
        raise KeyError("no such trial")
    td = jobs_dir / job / trial
    if not (td / "result.json").exists():
        raise KeyError("no such trial")
    ev = td / "artifacts" / "evidence"
    report = _json(ev / "report.json") or {}
    neutral = _json(ev / "neutral.json")
    rows_raw = _load_jsonl(ev / "changes.jsonl")
    changes = None
    if (ev / "changes.jsonl").exists():
        st = {"neutral": neutral, "world_run_id": None}
        idx: dict[int, dict[str, Any]] = {}
        by_row: dict[tuple[Any, Any, Any], list[dict[str, Any]]] = {}
        for e in report.get("events") or []:
            for c in e.get("changes") or []:
                if isinstance(c.get("id"), int):
                    idx[c["id"]] = {"process": e.get("process"), "event": e.get("id"), "actor": e.get("actor"),
                                    "at": e.get("at"), "kind": e.get("kind")}
            # the sidecar's events name their actor and target row, not change-log ids: match on those, in order
            t = e.get("target") or {}
            if e.get("status") == "ok" and e.get("actor") and t.get("table") and not e.get("changes"):
                by_row.setdefault((e["actor"], t["table"], t.get("rowid")), []).append(
                    {"process": e.get("process"), "event": e.get("id"), "actor": e.get("actor"), "at": e.get("at"),
                     "kind": e.get("kind"), "match": "row"})
        marks = neutral_marks(st, rows_raw)
        undone = set(marks["undone"])
        changes = []
        for r in rows_raw:
            w, rid = who(r.get("author")), int(r["id"])
            if w == "world" and rid not in idx:
                q = by_row.get((str(r.get("author"))[len("world:"):], r.get("table"), r.get("rowid")))
                if q:
                    idx[rid] = q.pop(0)
            changes.append({"id": rid, "author": r.get("author"), "who": w, "table": r.get("table"), "op": r.get("op"),
                            "rowid": r.get("rowid"), "changed": diff(r.get("op") or "", r.get("old"), r.get("new")),
                            "old": r.get("old"), "new": r.get("new"),
                            "event": idx.get(rid), "kept_by": marks["kept"].get(str(rid)),
                            "neutral": (("kept" if str(rid) in marks["kept"] else "undone" if rid in undone
                                         else "not undone") if w == "world" and marks["source"] else None)})
    files = []
    for p in sorted(td.rglob("*")):
        if p.is_file():
            rel = p.relative_to(td).as_posix()
            size = p.stat().st_size
            files.append({"path": rel, "size": size, "inline": size <= TEXT_MAX,
                          "url": f"/api/harbor/jobs/{job}/trials/{trial}/files/{rel}"})
    stdout = td / "verifier" / "test-stdout.txt"
    events = report.get("events") or []
    for e in events:
        e.pop("ops", None)
    return {"job": job, "trial": trial, "result": _json(td / "result.json"),
            "grading": _json(td / "verifier" / "grading.json"), "reward": _json(td / "verifier" / "reward.json"),
            "fair": _json(ev / "fair.json"), "neutral": neutral,
            "report": {k: v for k, v in report.items() if k not in ("events", "steps")},
            "events": events, "steps": report.get("steps") or [], "changes": changes,
            "test_stdout": stdout.read_text()[-20000:] if stdout.exists() else None, "files": files}


def trial_file(jobs_dir: Path, job: str, trial: str, rel: str) -> Path:
    if not SAFE_NAME.match(job) or not SAFE_NAME.match(trial) or ".." in rel.split("/") or rel.startswith("/"):
        raise KeyError("no such file")
    td = (jobs_dir / job / trial).resolve()
    p = (td / rel).resolve()
    if not p.is_file() or td not in p.parents:
        raise KeyError("no such file")
    return p
