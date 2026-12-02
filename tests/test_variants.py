"""Phase 4: task events, noise, the replayed static oracle, and variants as tasks."""

from __future__ import annotations

import json

from world_driver import events, fairgrade, oracles
from world_driver.engine import Engine
from world_driver.undo import revert
from world_driver.world import load_world

from .fakeclone import snapshot
from .test_discovery import fake_repo  # noqa: F401  (fixture)
from .test_engine import START, TABLES, setup  # noqa: F401  (fixture)


def _proc(world, kind: str, table: str) -> dict:
    return next(p for p in world.enabled() if p["kind"] == kind and p["table"] == table)


def test_faults_are_seeded_per_call():
    a, b, c = events.Faults(0.3, 7), events.Faults(0.3, 7), events.Faults(0.3, 8)
    fa = [a.next_fails() for _ in range(200)]
    assert fa == [b.next_fails() for _ in range(200)]  # same seed: the same calls fail
    assert fa != [c.next_fails() for _ in range(200)]
    assert 30 < sum(fa) < 90 and a.failed == sum(fa) and a.calls == 200
    assert not any(events.Faults(0.0, 7).next_fails() for _ in range(50))


def test_call_events_fire_once_in_order(setup):  # noqa: F811
    entry, _client, _db = setup
    world = load_world(entry)
    take = _proc(world, "take", "slots")
    evs = [{"name": "late", "process": take["name"], "where": '"id" = 101', "when": {"after_calls": 3}},
           {"name": "early", "process": take["name"], "where": '"id" = 100', "when": {"after_calls": 1}},
           {"name": "timed", "process": take["name"], "where": '"id" = 102', "when": {"at_s": 30}}]
    ce = events.CallEvents(evs, world)
    assert ce.due(0) == []
    assert [x[0] for x in ce.due(1)] == ["event:early"]
    assert ce.due(2) == [] and [x[0] for x in ce.due(5)] == ["event:late"] and ce.due(9) == []
    timed = events.scheduled(evs, world)
    assert [t["id"] for t in timed] == ["event:timed"] and timed[0]["t"] == 30.0
    assert len(events.scheduled(evs, world, human=True)) == 3  # a person: after_calls -> 30 s per call
    p = events.process_for(evs[1], world)
    assert p["target"]["where"] == '"id" = 100' and p["task_event"] == "early" and p["target"]["pinned"]


def test_task_events_are_part_of_the_task_not_the_world(setup):  # noqa: F811
    entry, client, db = setup
    world = load_world(entry)
    start = snapshot(db, TABLES[:-1])
    marker = client.marker()
    take = _proc(world, "take", "slots")
    arrival = _proc(world, "arrival", "messages")
    timed = events.scheduled([{"name": "says-name", "process": arrival["name"], "when": {"at_s": 15},
                               "values": {"body": "Call it Lark", "author_id": 2}}], world)
    eng = Engine(entry, world, client, mode="live", seed=5, start=START, record=False, driven=True, protect=False,
                 busy=0.0, task_events=timed, log=lambda _m: None)
    eng.begin()
    eng.advance(10.0)
    ce = events.CallEvents([{"name": "slot-gone", "process": take["name"], "where": '"id" = 100',
                             "when": {"after_calls": 1}}], world)
    for event_id, proc in ce.due(1):
        eng.inject(proc, event_id)
    eng.advance(0.0)
    eng.advance(10.0)  # t = 20: the timed arrival lands
    summary = eng.end()
    assert [r["status"] for r in eng.event_records] == ["ok", "ok"], eng.event_records
    assert summary["event_changes"] >= 2 and len(summary["task_events"]) == 2
    assert client.scalar("SELECT is_booked FROM slots WHERE id = 100") == 1
    assert client.scalar("SELECT COUNT(*) FROM messages WHERE body = 'Call it Lark' AND author_id = 2") == 1
    changes = client.since(marker)
    assert changes and all(events.is_event(c.author) for c in changes)
    assert not any(fairgrade.is_world(c) or fairgrade.is_agent(c) for c in changes)
    # the neutral grade never undoes a task event
    out = fairgrade.neutral_grade(client, {"id": "t"}, changes, lambda *_a: {"reward": 1.0}, lambda _c: b"{}", "")
    assert out["undone"] == 0 and client.scalar("SELECT is_booked FROM slots WHERE id = 100") == 1
    res = revert(client, client.since(marker))
    assert not res.errors and snapshot(db, TABLES[:-1]) == start


def test_replay_source_is_a_valid_static_oracle():
    calls = [{"method": "GET", "path": "/api/slots", "query": {"open": True}, "body": None},
             {"method": "POST", "path": "/api/book", "query": None, "body": {"slot": 100, "note": "it's \"fine\""}}]
    src = oracles.replay_source(calls)
    assert oracles.static_check(src) == []
    ns: dict = {}
    exec(compile(src.replace("from oracle_api import run", "run = None"), "replay", "exec"), ns)  # noqa: S102
    assert ns["CALLS"] == calls

    class FakeApi:
        def __init__(self):
            self.seen = []

        def call(self, *a):
            self.seen.append(a)

    api = FakeApi()
    assert ns["solve"](api) == "Done." and [x[:2] for x in api.seen] == [("GET", "/api/slots"), ("POST", "/api/book")]


def test_oracle_api_retries_transient_failures():
    from world_driver import oracle_api

    answers = iter([(503, {"detail": "x"}), (503, {"detail": "x"}), (200, {"ok": True})])
    seen = []

    def transport(method, path, query, body):
        seen.append(method)
        return next(answers)
    transport.done = lambda _a: None  # RPC-like: no sleeping between retries
    api = oracle_api.Api(transport)
    r = api.get("/api/x")
    assert r.ok and r.body == {"ok": True} and len(seen) == 3 and api.calls == 3
    always = oracle_api.Api(lambda *_a: (503, None))
    assert always.get("/api/x").status == 503 and always.calls == oracle_api.RETRIES + 1
    assert json.dumps(events.FAULT_BODY)


def test_semver_bump_and_heldout_commitment(tmp_path, monkeypatch):
    from world_driver import datasets

    item = {"clone": "c", "task_id": "a", "sha256": {"grader.py": "1"}}
    v, ch = datasets._bump(None, [item])
    assert v == "1.0.0" and ch["added"] == ["a"]
    prev = {"version": "1.2.3", "items": [item]}
    assert datasets._bump(prev, [item])[0] == "1.2.4"  # only metadata
    assert datasets._bump(prev, [item, {**item, "task_id": "b"}])[0] == "1.3.0"  # added
    assert datasets._bump(prev, [{**item, "sha256": {"grader.py": "2"}}])[0] == "2.0.0"  # changed
    assert datasets._bump(prev, [])[0] == "2.0.0"  # removed
    monkeypatch.setattr(datasets, "DATASETS", tmp_path / "datasets")
    monkeypatch.setattr(datasets, "STATE", tmp_path / "state")
    ds = datasets.create("toy-set", "Toy", "", items=[{"clone": "c", "task_id": "a"}])
    held = datasets._heldout(ds)
    assert len(held["seeds"]) == 5 and not set(held["seeds"]) & set(ds["seeds"]["dev"])
    assert datasets._heldout(ds) == held  # drawn once
    assert datasets.commitment(held) != datasets.commitment({**held, "seeds": held["seeds"][::-1]})
    assert (tmp_path / "state" / "toy-set" / "heldout.json").stat().st_mode & 0o077 == 0  # owner only
    import pytest

    with pytest.raises(ValueError):
        datasets.create("toy-set")
    with pytest.raises(ValueError):
        datasets.create("Bad Name")


def test_canary_is_stamped_everywhere_but_the_instruction(tmp_path):
    from world_driver import harbor

    d = tmp_path / "task"
    (d / "tests").mkdir(parents=True)
    (d / "solution").mkdir()
    (d / "instruction.md").write_text("Do the thing.\n")
    (d / "task.toml").write_text('schema_version = "1.4"\n')
    (d / "tests" / "test.sh").write_text("#!/usr/bin/env bash\necho hi\n")
    (d / "tests" / "meta.json").write_text('{"task_id": "x"}')
    (d / "tests" / "data.json").write_text('{"k": 1}')
    (d / "solution" / "oracle.py").write_text("print(1)\n")
    (d / "README.md").write_text("# card\n")
    guid = "1234-abcd"
    assert set(harbor.canary_missing(d, guid)) == {"task.toml", "tests/test.sh", "tests/meta.json",
                                                    "solution/oracle.py", "README.md"}
    harbor.stamp_canary(d, guid)
    assert harbor.canary_missing(d, guid) == []
    assert guid not in (d / "instruction.md").read_text()
    assert (d / "tests" / "test.sh").read_text().startswith("#!/usr/bin/env bash\n# BENCHMARK DATA")
    assert json.loads((d / "tests" / "meta.json").read_text())["canary"].endswith(guid)
    assert json.loads((d / "tests" / "data.json").read_text()) == {"k": 1}  # other JSON keeps its shape
    before = (d / "task.toml").read_text()
    harbor.stamp_canary(d, guid)
    assert (d / "task.toml").read_text() == before  # idempotent


def test_review_status_and_decisions(tmp_path, monkeypatch):
    from world_driver import review

    monkeypatch.setattr(review, "REVIEWS", tmp_path / "reviews")
    task_dir = tmp_path / "t1"
    task_dir.mkdir()
    (task_dir / "task.json").write_text('{"instructions": "x"}')
    (task_dir / "grader.py").write_text("def grader_fn(**k): return 1\n")
    entry = type("E", (), {"name": "c@tasks"})()
    task = {"id": "t1", "dir": str(task_dir), "source": "branch:b"}
    meta = {"status": "validated", "sha256": "o1"}
    monkeypatch.setattr(review.oracles, "load", lambda _e, _t, **_k: dict(meta))
    runs = {"t1": []}
    monkeypatch.setattr(review, "_runs_index", lambda: runs)
    assert review.status(entry, task)["status"] == "awaiting-solver"
    runs["t1"] = [{"run_id": "r", "doer": "agent", "passed": True, "at": "x"}]
    st = review.status(entry, task, diff={"band": "unsolved"})
    assert st["status"] == "awaiting-audit" and st["band"] == "hard (oracle only)"
    import pytest

    with pytest.raises(ValueError):
        review.decide(entry, task, "approve", "  ")  # a person must be named
    review.decide(entry, task, "approve", "Auditor A", "looks right")
    assert review.status(entry, task)["status"] == "approved"
    (task_dir / "grader.py").write_text("def grader_fn(**k): return 0\n")  # the grader changed after approval
    assert review.status(entry, task)["status"] == "changes-since-approval"
    review.decide(entry, task, "reject", "Auditor A")
    assert review.status(entry, task)["status"] == "rejected"
    meta["status"] = "failed"
    assert review.status(entry, {**task, "id": "t1"}, rec={"audits": []})["status"] == "awaiting-gate"


def test_event_from_menu_item_is_pinned_and_sanitised():
    from world_driver import variants

    arrival = {"id": "m2", "process": "arrival:messages", "kind": "arrival", "table": "messages",
               "where": '"conversation_id" = \'g1\'', "fixed": {"conversation_id": "g1"},
               "fill": {"author_id": [{"value": "u-2", "name": "Naomi"}, {"value": "u-3", "name": "Sofia"}],
                        "body": "the text you write"}}
    ev = variants.event_from(arrival, {"name": "Naomi Sends!", "after_calls": 9,
                                       "values": {"body": "Call it Lark", "author_id": "u-9", "is_admin": 1}})
    assert ev["name"] == "naomi-sends" and ev["when"] == {"after_calls": 5}  # clamped to 1..5
    assert ev["values"] == {"conversation_id": "g1", "body": "Call it Lark", "author_id": "u-2"}  # unknown dropped,
    # a person not on the list replaced by a listed one, the container kept
    take = {"id": "m1", "process": "take:slots.is_booked", "kind": "take", "table": "slots", "key": 100,
            "where": '"id" = 100', "set": {"is_booked": 1}}
    ev2 = variants.event_from(take, {"after_calls": 0, "values": {"x": 1}})
    assert ev2["when"] == {"after_calls": 1} and ev2["set"] == {"is_booked": 1} and ev2["key"] == 100
    assert "values" not in ev2
