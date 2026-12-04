"""The dashboard's read-only transparency views: change logs, neutral-grade marks, run files, Harbor trial evidence."""

from __future__ import annotations

import json

import pytest

from world_driver import changelog_view as cv
from world_driver import fairgrade
from world_driver.undo import Writer

from .test_discovery import fake_repo  # noqa: F401  (fixture)
from .test_engine import setup  # noqa: F401  (fixture)


def _jsonl(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


ROWS = [  # one attempt: the world takes a slot and posts a message; the agent books and edits the world's message
    {"id": 11, "table": "slots", "op": "UPDATE", "rowid": 100, "author": "world:patient-7",
     "old": {"id": 100, "is_booked": 0}, "new": {"id": 100, "is_booked": 1}},
    {"id": 12, "table": "messages", "op": "INSERT", "rowid": 5, "author": "world:patient-7",
     "old": None, "new": {"id": "W1", "body": "slot taken"}},
    {"id": 13, "table": "appointments", "op": "INSERT", "rowid": 9, "author": "System Trigger",
     "old": None, "new": {"id": 9, "provider_id": 10}},
    {"id": 14, "table": "messages", "op": "UPDATE", "rowid": 5, "author": "System Trigger",
     "old": {"id": "W1", "body": "slot taken"}, "new": {"id": "W1", "body": "edited"}},
    {"id": 15, "table": "notes", "op": "INSERT", "rowid": 1, "author": "world:event:reminder",
     "old": None, "new": {"id": 1, "text": "remember"}},
]


def test_who_and_diff():
    assert [cv.who(a) for a in ("world:patient-7", "world:event:x", "System Trigger", None)] == \
        ["world", "event", "agent", "agent"]
    assert cv.diff("UPDATE", {"a": 1, "b": 2}, {"a": 1, "b": 3}) == {"b": [2, 3]}
    assert cv.diff("INSERT", None, {"a": 1}) == {"a": 1}
    assert cv.diff("DELETE", {"a": 1}, None) == {"a": 1}


def test_neutral_plan_matches_neutral_grade_rule():
    changes = [cv._as_change(r) for r in ROWS]
    undo, kept = fairgrade.neutral_plan(changes)
    assert [c.id for c in undo] == [11]  # the world's slot take
    assert [(c.id, by) for c, by in kept] == [(12, 14)]  # the agent edited the world's message afterwards


def test_neutral_grade_records_the_ids(setup):  # noqa: F811
    entry, client, db = setup
    marker = client.marker()
    w = Writer(client, "patient-7")
    w.update("slots", [100], {"is_booked": 1})
    w.insert("messages", {"id": "W1", "author_id": 2, "body": "slot taken", "created_at": "2026-07-23 14:00:00"})
    w.finish()
    client.execute("UPDATE messages SET body = 'edited' WHERE id = 'W1'")
    changes = client.since(marker)
    out = fairgrade.neutral_grade(client, {"id": "t"}, changes, lambda *_a: {"reward": 1.0}, lambda _c: b"{}", "")
    world = [c for c in changes if c.author.startswith("world:")]
    edit = next(c for c in changes if c.author == "System Trigger")
    assert out["undone"] == 1 and out["kept"] == 1
    assert out["undone_ids"] == [world[0].id]
    assert out["kept_ids"] == [{"world": world[1].id, "by": edit.id}]


def _run(tmp_path, neutral):
    runs = tmp_path / "runs"
    d = runs / "tasks" / "r1"
    d.mkdir(parents=True)
    _jsonl(d / "changes-dynamic.jsonl", ROWS)
    (d / "reward.json").write_text("{}")
    wr = runs / "wr1"
    wr.mkdir()
    _jsonl(wr / "events.jsonl", [{"id": "take#1", "process": "take:slots.is_booked", "actor": "patient-7",
                                  "at": "2026-07-23T14:00:00", "kind": "take", "changes": [{"id": 11}, {"id": 12}]}])
    state = {"world_run_id": "wr1", "neutral": neutral}
    return runs, d, state


def test_run_changes_recorded_marks_and_event_links(tmp_path):
    runs, d, state = _run(tmp_path, {"undone": 1, "kept": 1, "undone_ids": [11], "kept_ids": [{"world": 12, "by": 14}]})
    out = cv.run_changes(d, runs, state)
    assert out["available"] == ["dynamic"] and out["neutral_source"] == "recorded"
    assert out["counts"] == {"agent": 2, "world": 2, "event": 1}
    by = {r["id"]: r for r in out["rows"]}
    assert by[11]["neutral"] == "undone" and by[11]["event"]["process"] == "take:slots.is_booked"
    assert by[12]["neutral"] == "kept" and by[12]["kept_by"] == 14
    assert by[13]["neutral"] is None and by[15]["neutral"] is None  # agent and task-event rows are never undone
    assert by[14]["changed"] == {"body": ["slot taken", "edited"]}
    with pytest.raises(ValueError):
        cv.run_changes(d, runs, state, "nope")


def test_run_changes_recomputes_marks_for_older_runs(tmp_path):
    runs, d, state = _run(tmp_path, {"undone": 1, "kept": 1})  # saved before the ids were recorded
    out = cv.run_changes(d, runs, state)
    assert out["neutral_source"] == "recomputed" and out["undone"] == 1 and out["kept"] == 1
    runs, d, state = _run(tmp_path / "x", None)  # no neutral grade: no marks
    assert all(r["neutral"] is None for r in cv.run_changes(d, runs, state)["rows"])


def test_run_files_and_safe_file(tmp_path):
    runs, d, state = _run(tmp_path, None)
    files = cv.run_files(d, runs, state)
    assert {(f["group"], f["name"]) for f in files} == {
        ("task run", "changes-dynamic.jsonl"), ("task run", "reward.json"), ("world run (dynamic)", "events.jsonl")}
    assert cv.safe_file(d, "reward.json") == d / "reward.json"
    for bad in ("../r1/reward.json", ".hidden", "missing.json", "a/b"):
        with pytest.raises(KeyError):
            cv.safe_file(d, bad)


def test_live_changelog_filters(setup):  # noqa: F811
    entry, client, db = setup
    w = Writer(client, "patient-7")
    w.update("slots", [100], {"is_booked": 1})
    w.finish()
    client.execute("UPDATE messages SET body = 'hi' WHERE rowid = (SELECT MIN(rowid) FROM messages)")
    out = cv.live_changelog(client)
    assert out["total"] == out["counts"]["world"] + out["counts"]["agent"] + out["counts"]["event"]
    assert out["counts"]["world"] >= 1 and out["counts"]["agent"] >= 1
    ids = [r["id"] for r in out["rows"]]
    assert ids == sorted(ids, reverse=True) and out["max_id"] == ids[0]  # newest first
    world = cv.live_changelog(client, who_="world")
    assert world["rows"] and all(r["author"].startswith("world:") for r in world["rows"])
    assert all(r["table"] == "slots" for r in cv.live_changelog(client, table="slots")["rows"])
    assert cv.live_changelog(client, after=out["max_id"])["rows"] == []
    assert all(r["id"] < ids[0] for r in cv.live_changelog(client, before=ids[0])["rows"])
    assert cv.live_changelog(client, q="patient-7")["rows"]
    assert cv.live_changelog(client, q="it's")["rows"] == []  # quotes are escaped
    one = cv.live_changelog(client, limit=1)
    assert len(one["rows"]) == 1 and one["more"] == (out["total"] > 1)
    with pytest.raises(ValueError):
        cv.live_changelog(client, who_="robots")


def test_trial_view_and_files(tmp_path):
    jobs = tmp_path / "harbor"
    td = jobs / "job1" / "trial1"
    ev = td / "artifacts" / "evidence"
    ev.mkdir(parents=True)
    (td / "verifier").mkdir()
    (td / "result.json").write_text(json.dumps({"task_name": "t", "agent_info": {"name": "oracle"}}))
    (td / "verifier" / "grading.json").write_text(json.dumps({"verdict": {"verdict": "pass"}}))
    (ev / "report.json").write_text(json.dumps({"events": [{"process": "take:slots.is_booked", "id": "e1", "ops": [1],
                                                             "changes": [{"id": 11}]}], "steps": [], "changes": {}}))
    (ev / "neutral.json").write_text(json.dumps({"undone": 1, "kept": 0, "undone_ids": [11], "kept_ids": []}))
    t = cv.trial_view(jobs, "job1", "trial1")
    assert t["changes"] is None and "ops" not in t["events"][0]  # an old trial: no row-level log
    _jsonl(ev / "changes.jsonl", ROWS[:3])
    t = cv.trial_view(jobs, "job1", "trial1")
    assert [(r["id"], r["neutral"]) for r in t["changes"]] == [(11, "undone"), (12, "not undone"), (13, None)]
    assert t["changes"][0]["event"]["process"] == "take:slots.is_booked"
    paths = {f["path"] for f in t["files"]}
    assert paths >= {"result.json", "verifier/grading.json", "artifacts/evidence/changes.jsonl"}
    assert cv.trial_file(jobs, "job1", "trial1", "verifier/grading.json").name == "grading.json"
    for bad in ("../../x", "/etc/passwd", "verifier/../../job1"):
        with pytest.raises(KeyError):
            cv.trial_file(jobs, "job1", "trial1", bad)
    with pytest.raises(KeyError):
        cv.trial_view(jobs, "..", "trial1")


def test_trial_view_links_sidecar_events_by_actor_and_row(tmp_path):
    jobs = tmp_path / "harbor"
    td = jobs / "job1" / "trial1"
    ev = td / "artifacts" / "evidence"
    ev.mkdir(parents=True)
    (td / "result.json").write_text("{}")
    tgt = {"table": "slots", "key": {"id": 100}, "rowid": 100}
    (ev / "report.json").write_text(json.dumps({"events": [  # the sidecar's format: actor + target, no change ids
        {"process": "cancel:x", "status": "noop", "actor": None, "target": None, "at": "t0"},
        {"process": "take:slots.is_booked", "status": "ok", "actor": "patient-7", "target": tgt, "at": "t1"},
        {"process": "take:slots.is_booked", "status": "ok", "actor": "patient-8", "target": tgt, "at": "t2"}]}))
    _jsonl(ev / "changes.jsonl", [ROWS[0], {**ROWS[0], "id": 16, "author": "world:patient-8"},
                                  {**ROWS[0], "id": 17, "author": "world:patient-9"}, ROWS[2]])
    by = {r["id"]: r["event"] for r in cv.trial_view(jobs, "job1", "trial1")["changes"]}
    assert (by[11]["at"], by[11]["match"]) == ("t1", "row") and by[16]["at"] == "t2"
    assert by[17] is None and by[13] is None  # no event with that actor; agent rows have none
