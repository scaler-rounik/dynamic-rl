"""Phase 2: fair grading (neutral grade, void, collateral, causality) and the driven engine's exact replay."""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
from types import SimpleNamespace

from world_driver import fairgrade
from world_driver.engine import Engine
from world_driver.undo import Writer, revert
from world_driver.world import load_world

from .fakeclone import snapshot
from .test_discovery import fake_repo  # noqa: F401  (fixture)
from .test_engine import START, TABLES, setup  # noqa: F401  (fixture)


def test_verdict_cases():
    assert fairgrade.verdict(1.0, 1.0, 1.0, [])["verdict"] == "pass"
    assert fairgrade.verdict(0.0, 1.0, 1.0, [])["verdict"] == "pass-world-broke-raw-check"
    v = fairgrade.verdict(1.0, 0.0, None, [])
    assert v["verdict"] == "fail-relied-on-world" and v["reward"] == 0.0
    assert fairgrade.verdict(0.0, None, 1.0, [])["reward"] == 0.0  # nothing undone: the raw grade stands
    void = fairgrade.verdict(0.0, 0.0, 1.0, ["take_slot"])  # the world took every slot; the agent can do it off
    assert void["void"] and void["reward"] is None
    # exhausted but the agent also fails with the world off: its own failure, not void
    assert fairgrade.verdict(0.0, 0.0, 0.0, ["take_slot"])["verdict"] == "fail"
    assert fairgrade.verdict(1.0, 1.0, 1.0, ["take_slot"])["verdict"] == "pass"  # found another option anyway


def test_exhausted_causality_and_collateral():
    events = [{"process": "take_slot@task", "status": "ok", "attempt": "dynamic", "at": "a", "wall": "2026-01-01T00:00:01"},
              {"process": "take_slot@task", "status": "noop", "attempt": "dynamic", "at": "b", "wall": "2026-01-01T00:00:02"},
              {"process": "new_message@task", "status": "noop", "attempt": "dynamic", "at": "c", "wall": "2026-01-01T00:00:03"},
              {"process": "take_slot@task", "status": "noop", "attempt": "world-only", "at": "d", "wall": "2026-01-01T00:00:04"}]
    kinds = {"take_slot": "take", "new_message": "arrive"}
    assert fairgrade.exhausted(events, kinds) == ["take_slot"]  # only taking processes, only this attempt
    assert fairgrade.exhausted(events, kinds, until_wall="2026-01-01T00:00:01") == []  # ran out after the agent
    steps = [{"attempt": "dynamic", "tool": "call_api", "call": "GET /api/slots", "status": 200, "at": "2026-01-01T00:00:00"},
             {"attempt": "dynamic", "tool": "call_api", "call": "POST /api/drafts", "status": 422, "at": "2026-01-01T00:00:05"},
             {"attempt": "dynamic", "tool": "call_api", "call": "POST /api/drafts", "status": 201, "at": "2026-01-01T00:00:06"}]
    first = fairgrade.first_agent_write(steps)
    assert first == "2026-01-01T00:00:06"  # the first write that worked
    impact = {"hits": [{"level": "target", "at": "a"}, {"level": "context", "at": "b"}]}
    m = fairgrade.met_world(impact, events, first)
    assert m["met"] and m["hits"] == 1 and m["before_first_write"] == 1
    ch = lambda t, op: SimpleNamespace(table=t, op=op)  # noqa: E731
    col = fairgrade.collateral({"tables": ["booking_drafts"]}, [ch("booking_drafts", "INSERT"), ch("notifications", "INSERT"),
                                                               ch("reviews", "DELETE")], {"slots"})
    assert col["unexpected"] == [{"table": "reviews", "op": "DELETE", "n": 1}] and not col["ok"]
    assert col["side_effect_tables"] == ["notifications"]


def test_neutral_grade_undoes_only_the_world(setup):  # noqa: F811
    entry, client, db = setup
    start = snapshot(db, TABLES[:-1])
    marker = client.marker()
    # the world takes slot 100 and posts a message; the agent books provider 10 and edits the world's message
    w = Writer(client, "patient-7")  # labelled world:patient-7
    w.update("slots", [100], {"is_booked": 1})
    w.insert("messages", {"id": "W1", "author_id": 2, "body": "slot taken", "created_at": "2026-07-23 14:00:00"})
    w.finish()
    # the agent's writes go through the app, so the triggers label them 'System Trigger'
    client.execute("INSERT INTO appointments VALUES (9, 1, 10, 'upcoming', 1.0, '2026-07-26 09:00:00')")
    client.execute("UPDATE messages SET body = 'edited' WHERE id = 'W1'")
    assert {c.author for c in client.since(marker)} == {"world:patient-7", "System Trigger"}
    seen = {}

    def grade(task, state, response):
        seen.update(json.loads(state))
        return {"reward": 1.0 if any(r["provider_id"] == 10 and r["id"] == 9 for r in seen["appointments"]) else 0.0}

    def fetch(c):
        return json.dumps({t: c.query(f"SELECT * FROM {t}") for t in ("slots", "appointments", "messages")}).encode()

    out = fairgrade.neutral_grade(client, {"id": "t"}, client.since(marker), grade, fetch, "done")
    assert out["grade"]["reward"] == 1.0 and out["undone"] == 1 and out["kept"] == 1
    slot100 = next(r for r in seen["slots"] if r["id"] == 100)
    assert slot100["is_booked"] == 0  # the world's take is undone
    assert any(r["id"] == "W1" and r["body"] == "edited" for r in seen["messages"])  # the agent built on it: kept
    # the run's final undo restores the start exactly
    res = revert(client, client.since(marker))
    assert not res.errors and snapshot(db, TABLES[:-1]) == start


def _world_log(entry, client, seed):
    world = load_world(entry)
    eng = Engine(entry, world, client, mode="live", seed=seed, start=START, record=False, driven=True,
                 protect=False, busy=40, log=lambda _m: None)
    events = []
    eng.begin(lambda r: events.append({k: r.get(k) for k in ("at", "process", "status", "target", "note")}))
    for _ in range(30):  # e.g. an agent's 30 actions under the step policy
        eng.advance(10.0)
    summary = eng.end()
    return events, summary


def test_driven_engine_replays_the_same_world_log(setup):  # noqa: F811
    entry, client, db = setup
    start = snapshot(db, TABLES[:-1])
    marker = client.marker()
    a, sa = _world_log(entry, client, 7)
    revert(client, client.since(marker))
    assert snapshot(db, TABLES[:-1]) == start
    b, sb = _world_log(entry, client, 7)
    assert a and a == b and sa["checksums"] == sb["checksums"] and sa["virtual_elapsed_s"] == 300.0
    revert(client, client.since(marker))
    c, sc = _world_log(entry, client, 8)
    assert c != a  # another seed, another world


def test_exhausted_only_take_counts_for_void_and_human_causality():
    events = [{"process": "cancel:appointments@task", "status": "noop", "attempt": "dynamic", "at": "x", "wall": "1"}]
    kinds = {"cancel:appointments": "cancel"}
    assert fairgrade.exhausted(events, kinds) == ["cancel:appointments"]  # reported
    assert fairgrade.exhausted(events, kinds, only=fairgrade.USE_UP) == []  # but cannot void a run
    ch = [SimpleNamespace(id=1, table="slots", rowid=5, author="world:p", new={"id": 5}, old={"id": 5}),
          SimpleNamespace(id=2, table="drafts", rowid=1, author="System Trigger", new={"id": 1}, old=None),
          SimpleNamespace(id=3, table="slots", rowid=6, author="world:p", new={"id": 6}, old={"id": 6})]
    impact = {"hits": [{"level": "related", "table": "slots", "key": {"id": 5}},
                       {"level": "related", "table": "slots", "key": {"id": 6}}]}
    m = fairgrade.met_world(impact, [], None, changes=ch)  # a person did the task: the change log orders it
    assert m["met"] and m["before_first_write"] == 1 and m["by"] == "change log"
