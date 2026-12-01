from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

from world_driver import features as feats
from world_driver import tasks
from world_driver.client import CloneClient, LocalTransport
from world_driver.taskrun import aimed_events

MD = """# App features

## Grader Helpers
helpers here

## Booking

<!-- feature-uuid: 1111 -->
### Start a booking (create a draft)

Creates a draft.
- Table: `booking_drafts`

**DB Tables Impacted:**
- `booking_drafts` — new row

<!-- feature-uuid: 2222 -->
### Cancel an appointment

**APIs Called:**
- `POST /api/appointments/{id}/cancel` — cancels
"""

GRADER = '''
from grader.utils import run_evaluation_criteria
TARGET_PROVIDER_ID = 7

def eval_draft(model_response, current_state, **kwargs):
    rows = (current_state.get("state") or current_state).get("booking_drafts") or []
    return 1.0 if any(r.get("provider_id") == TARGET_PROVIDER_ID for r in rows) else 0.0

def eval_boom(model_response, current_state, **kwargs):
    raise KeyError("appointments")

def grader_fn(model_response, current_state, **kwargs):
    return run_evaluation_criteria(model_response=model_response, current_state=current_state,
                                   eval_globals=globals(), **kwargs)
'''


def test_features_parse_find_and_replace():
    parsed = feats.parse(MD)
    titles = [f["title"] for f in parsed["features"]]
    assert titles == ["Start a booking (create a draft)", "Cancel an appointment"]
    first = parsed["features"][0]
    assert first["uuid"] == "1111" and first["group"] == "Booking" and "booking_drafts" in first["tables"]
    assert first["text"].startswith("<!-- feature-uuid: 1111 -->")
    assert parsed["features"][1]["apis"] == ["POST /api/appointments/{id}/cancel"]
    assert feats.find(MD, "start a booking create a draft")["uuid"] == "1111"
    assert feats.find(MD, "Something else entirely") is None
    new = feats.replace_section(MD, first, "<!-- feature-uuid: 1111 -->\n### Start a booking (create a draft)\n\nNew.\n")
    assert "Creates a draft." not in new and "New." in new and "### Cancel an appointment" in new
    assert feats.diff(MD, new).count("\n-") >= 1


def _task(tmp: Path, criteria: list[dict]) -> dict:
    d = tmp / "grader" / "staging" / "t1"
    d.mkdir(parents=True)
    (d / "grader.py").write_text(GRADER)
    (d / "auxiliary_data.json").write_text(json.dumps({"evaluation_criterias": criteria}))
    (d / "task.json").write_text("{}")
    return {"id": "t1", "source": "generated:x", "root": str(tmp), "dir": str(d)}


def test_grade_with_the_shim(tmp_path: Path):
    t = _task(tmp_path, [{"name": "draft for 7", "eval_function_name": "eval_draft"}])
    done = json.dumps({"state": {"booking_drafts": [{"provider_id": 7}]}}).encode()
    assert tasks.grade(t, done)["reward"] == 1.0
    assert tasks.grade(t, json.dumps({"booking_drafts": []}).encode())["reward"] == 0.0


def test_grade_reports_the_criterion_that_crashed(tmp_path: Path):
    t = _task(tmp_path, [{"name": "draft for 7", "eval_function_name": "eval_draft"},
                         {"name": "appointment canceled", "eval_function_name": "eval_boom"}])
    g = tasks.grade(t, json.dumps({"booking_drafts": [{"provider_id": 7}]}).encode())
    assert g["reward"] == 0.5 and "KeyError" in g["error"]
    assert [c["passed"] for c in g["criteria"]] == [True, False] and "appointments" in g["criteria"][1]["error"]


def test_aimed_events_restrict_processes_to_the_task_rows(tmp_path: Path):
    db = tmp_path / "a.db"
    con = sqlite3.connect(db)
    con.executescript("""
        CREATE TABLE providers (id INTEGER PRIMARY KEY, rating REAL);
        CREATE TABLE slots (id INTEGER PRIMARY KEY, provider_id INTEGER REFERENCES providers(id), booked INTEGER);
        CREATE TABLE reviews (id INTEGER PRIMARY KEY, body TEXT);
    """)
    con.close()
    client = CloneClient("x", LocalTransport(str(db), {}))
    procs = [{"name": "take:slots.booked", "kind": "take", "table": "slots", "target": {"where": "booked = 0"}},
             {"name": "drift:providers.rating", "kind": "drift", "table": "providers"},
             {"name": "arrival:reviews", "kind": "arrival", "table": "reviews"},
             {"name": "talk:x", "kind": "talk", "table": "slots"}]
    world = SimpleNamespace(enabled=lambda: procs)
    ev = aimed_events(world, client, {"providers": [7]}, 2)
    by = {}
    for e in ev:
        by.setdefault(e["proc"]["name"], []).append(e)
    assert set(by) == {"take:slots.booked@task", "drift:providers.rating@task"}   # reviews/talk are not aimed
    assert by["take:slots.booked@task"][0]["proc"]["target"]["where"] == '("provider_id" IN (7)) AND (booked = 0)'
    assert by["drift:providers.rating@task"][0]["proc"]["target"]["where"] == '("id" IN (7))'
    assert all(len(v) == 2 for v in by.values()) and procs[0]["target"]["where"] == "booked = 0"  # originals untouched
    assert aimed_events(world, client, {"providers": [7]}, 0) == []
