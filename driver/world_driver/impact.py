"""Which grader tasks the world's changes touched.

`protected.json` (written by `wd init`) maps every grader task to the tables it reads and the rows it names.
With protection off (`wd run --unprotected`, task runs), the world may change those rows; this module says,
for each task, how close the world came:

- target:  the world changed a row the task names (the slot it should book, the message it should edit);
- related: the world changed a row that points at one (a slot of the provider the task names, a review of it);
- context: the world changed some row of a table the task reads;
- untouched.

It works on recorded changes ({table, op, old, new, ...}), so it still works after a run was reset.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from .client import CloneClient
from .registry import CloneEntry

LEVELS = ("target", "related", "context")
MAX_HITS = 40


def load_tasks(entry: CloneEntry) -> dict[str, dict[str, Any]]:
    path = entry.dir / "protected.json"
    return (json.loads(path.read_text()).get("tasks") or {}) if path.exists() else {}


def _summary(change: dict[str, Any]) -> dict[str, Any]:
    """UPDATE: {column: [old, new]} for the columns that changed; INSERT/DELETE: the row's first columns."""
    old, new = change.get("old") or {}, change.get("new") or {}
    if change.get("op") == "UPDATE":
        return {k: [_short(old.get(k)), _short(v)] for k, v in new.items() if old.get(k) != v}
    return {k: _short(v) for k, v in list((new or old).items())[:8]}


def _short(v: Any) -> Any:
    return v[:157] + "..." if isinstance(v, str) and len(v) > 160 else v


class TaskIndex:
    """Rows and tables named by tasks, for fast lookup while changes stream in."""

    def __init__(self, tasks: dict[str, dict[str, Any]], only: Iterable[str] | None = None):
        keep = set(only) if only is not None else None
        self.tasks = {k: v for k, v in tasks.items() if keep is None or k in keep}
        self.by_row: dict[tuple[str, str], set[str]] = defaultdict(set)
        self.by_table: dict[str, set[str]] = defaultdict(set)
        for task_id, t in self.tasks.items():
            for table, keys in (t.get("rows") or {}).items():
                for k in keys:
                    self.by_row[(table, str(k))].add(task_id)
            for table in t.get("tables") or []:
                self.by_table[table].add(task_id)


class ImpactTracker:
    """Feed it the world's changes as they happen; ask it for the per-task impact at any time."""

    def __init__(self, client: CloneClient, index: TaskIndex):
        self.c = client
        self.index = index
        self.hits: dict[str, dict[str, Any]] = {}
        self.world_changes = 0

    def add(self, change: dict[str, Any], actor: str | None = None, at: str | None = None,
            event: str | None = None) -> None:
        self.world_changes += 1
        table = change.get("table") or ""
        rows = [r for r in (change.get("new"), change.get("old")) if r]
        if not rows:
            return
        pk = self.c.primary_key(table) if table in self.c.tables else []
        found: dict[str, tuple[str, str | None]] = {}  # task -> (level, via)
        if len(pk) == 1:
            for r in rows:
                for task in self.index.by_row.get((table, str(r.get(pk[0]))), ()):
                    found[task] = ("target", None)
        if table in self.c.tables:
            for fk in self.c.foreign_keys(table):
                for r in rows:
                    value = r.get(fk.column)
                    if value is None:
                        continue
                    for task in self.index.by_row.get((fk.ref_table, str(value)), ()):
                        found.setdefault(task, ("related", f"{table}.{fk.column} -> {fk.ref_table} {value}"))
        for task in self.index.by_table.get(table, ()):
            found.setdefault(task, ("context", None))
        if not found:
            return
        key = rows[0].get(pk[0]) if len(pk) == 1 else change.get("rowid")
        hit = {"table": table, "op": change.get("op"), "key": key, "actor": actor, "at": at, "event": event,
               "changed": _summary(change)}
        for task, (level, via) in found.items():
            h = self.hits.setdefault(task, {"level": "context", "count": 0, "hits": []})
            if LEVELS.index(level) < LEVELS.index(h["level"]):
                h["level"] = level
            h["count"] += 1
            if len(h["hits"]) < MAX_HITS or level != "context":
                h["hits"].append({**hit, "level": level, **({"via": via} if via else {})})
                if len(h["hits"]) > MAX_HITS * 2:  # keep the closest hits when a busy table floods the list
                    h["hits"].sort(key=lambda x: LEVELS.index(x["level"]))
                    del h["hits"][MAX_HITS:]

    def report(self) -> dict[str, Any]:
        counts = {lvl: 0 for lvl in LEVELS}
        for h in self.hits.values():
            counts[h["level"]] += 1
        counts["untouched"] = len(self.index.tasks) - len(self.hits)
        order = sorted(self.hits.items(), key=lambda kv: (LEVELS.index(kv[1]["level"]), -kv[1]["count"], kv[0]))
        return {"tasks_known": len(self.index.tasks), "world_changes": self.world_changes, "counts": counts,
                "tasks": {k: {**v, "branch": self.index.tasks[k].get("branch"), "dir": self.index.tasks[k].get("dir")}
                          for k, v in order}}


def from_events(entry: CloneEntry, client: CloneClient, events_path: Path,
                only: Iterable[str] | None = None) -> dict[str, Any]:
    """Impact of a recorded run (its events.jsonl), whether or not it was reset since."""
    tracker = ImpactTracker(client, TaskIndex(load_tasks(entry), only))
    if events_path.exists():
        for line in events_path.read_text().splitlines():
            rec = json.loads(line)
            if rec.get("status") != "ok":
                continue
            for ch in rec.get("changes") or []:
                tracker.add(ch, actor=rec.get("actor"), at=rec.get("at"), event=rec.get("id"))
    return tracker.report()
