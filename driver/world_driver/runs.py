"""Reset and replay, from the clone's change log and a run's records."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .client import Change, CloneClient
from .registry import RUNS_DIR, client_for
from .undo import RevertResult, Writer, revert
from .engine import change_digest


def run_dir(run_id: str) -> Path:
    path = RUNS_DIR / run_id
    if not (path / "meta.json").exists():
        raise FileNotFoundError(f"no run {run_id!r} in {RUNS_DIR}")
    return path


def load_meta(run_id: str) -> dict[str, Any]:
    return json.loads((run_dir(run_id) / "meta.json").read_text())


def reset_run(run_id: str, client: CloneClient | None = None, everything: bool = False) -> RevertResult:
    """Undo the run's world changes. With `everything`, also undo every agent and human change since the run
    started (a training episode back to its exact start); the count of those is reported in `people`."""
    meta = load_meta(run_id)
    client = client or client_for(meta["clone"])
    changes = client.since(int(meta["start_marker"]))
    if not everything:
        changes = [c for c in changes if c.author.startswith("world:")]
    result = revert(client, changes)
    result.people = sum(1 for c in changes if not c.author.startswith("world:"))
    return result


def world_changes(client: CloneClient) -> list[Change]:
    rows = client.query("SELECT id, change_id, author, details FROM dbchangelog WHERE author LIKE 'world:%' ORDER BY id")
    return [Change.from_row(r) for r in rows]


def reset_clone(clone: str, client: CloneClient | None = None) -> RevertResult:
    """Undo every change the driver made (rows labelled world:*), newest first; agent and human rows stay."""
    client = client or client_for(clone)
    return revert(client, world_changes(client))


def replay(run_id: str, client: CloneClient | None = None) -> dict[str, Any]:
    """Revert to the run's start, then re-apply its recorded operations in order, and compare the results."""
    path = run_dir(run_id)
    meta = load_meta(run_id)
    client = client or client_for(meta["clone"])
    undone = reset_run(run_id, client, everything=True)  # replay needs the exact start state
    if undone.errors:
        raise RuntimeError(f"could not return to the run's start: {undone.errors[:3]}")
    start = client.marker()
    applied = mismatches = 0
    problems: list[str] = []
    for line in (path / "events.jsonl").read_text().splitlines():
        rec = json.loads(line)
        if rec["status"] != "ok" or not rec.get("ops"):
            continue
        w = Writer(client, rec["actor"] or "replay")
        for op in rec["ops"]:
            w.run(op["sql"], op["table"], op.get("rowids") or [], op.get("row"))
        got = [(c.table, c.op, c.new, c.old) for c in w.finish()]
        want = [(c["table"], c["op"], c["new"], c["old"]) for c in rec["changes"]]
        applied += 1
        if sorted(json.dumps(x, sort_keys=True) for x in got) != sorted(json.dumps(x, sort_keys=True) for x in want):
            mismatches += 1
            problems.append(f"{rec['id']}: recorded {len(want)} changes, replay produced {len(got)} different ones")
    mine = [c for c in client.since(start) if c.author.startswith("world:")]
    digest = change_digest(mine)
    recorded = json.loads((path / "checksums.json").read_text()) if (path / "checksums.json").exists() else None
    result = {"run_id": run_id, "events_applied": applied, "mismatched_events": mismatches, "problems": problems[:20],
              "checksums": digest, "matches_recorded_checksums": digest == recorded if recorded is not None else None}
    (path / "replay.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
