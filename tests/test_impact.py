from __future__ import annotations

import sqlite3
from pathlib import Path

from world_driver.client import CloneClient, LocalTransport
from world_driver.impact import ImpactTracker, TaskIndex


def test_impact_levels(tmp_path: Path):
    db = tmp_path / "z.db"
    con = sqlite3.connect(db)
    con.executescript("""
        CREATE TABLE providers (id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE slots (id INTEGER PRIMARY KEY, provider_id INTEGER REFERENCES providers(id), booked INTEGER);
        CREATE TABLE drafts (id INTEGER PRIMARY KEY, provider_id INTEGER REFERENCES providers(id));
    """)
    con.close()
    client = CloneClient("rl_fake", LocalTransport(str(db), {}))
    tasks = {"book": {"tables": ["drafts"], "rows": {"providers": [7]}},
             "rename": {"tables": ["providers"], "rows": {"providers": [7]}},
             "other": {"tables": ["drafts"], "rows": {}},
             "quiet": {"tables": ["nothing"], "rows": {}}}
    t = ImpactTracker(client, TaskIndex(tasks))
    t.add({"table": "slots", "op": "UPDATE", "old": {"id": 1, "provider_id": 7, "booked": 0},
           "new": {"id": 1, "provider_id": 7, "booked": 1}}, actor="patient-3")
    t.add({"table": "providers", "op": "UPDATE", "old": {"id": 7, "name": "Dr A"}, "new": {"id": 7, "name": "Dr B"}})
    t.add({"table": "drafts", "op": "INSERT", "new": {"id": 9, "provider_id": 8}})
    r = t.report()
    assert r["tasks"]["book"]["level"] == "target"          # the provider row it names changed
    assert r["tasks"]["rename"]["level"] == "target"
    assert r["tasks"]["other"]["level"] == "context"        # a new draft in a table it reads
    assert "quiet" not in r["tasks"] and r["counts"] == {"target": 2, "related": 0, "context": 1, "untouched": 1}
    slot_hit = next(h for h in r["tasks"]["book"]["hits"] if h["table"] == "slots")
    assert slot_hit["level"] == "related" and slot_hit["changed"] == {"booked": [0, 1]}
    assert "providers 7" in slot_hit["via"] and slot_hit["actor"] == "patient-3"
