from __future__ import annotations

import datetime as dt
from pathlib import Path

from world_driver.client import CloneClient, LocalTransport
from world_driver.templates import Learner

from .fakeclone import build, snapshot

NOW = dt.datetime(2026, 7, 23, 0, 0, tzinfo=dt.timezone.utc)

OPENAPI = {
    "openapi": "3.1.0",
    "paths": {
        "/api/slots/{slot_id}/book": {"post": {
            "parameters": [{"name": "slot_id", "in": "path", "required": True, "schema": {"type": "integer"}}],
            "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Book"}}}}}},
        "/api/sql": {"post": {}},  # platform route: never called
        "/api/noop": {"post": {}},
    },
    "components": {"schemas": {"Book": {"type": "object", "required": ["note"],
                                        "properties": {"note": {"type": "string"}}}}},
}


def book(t: LocalTransport, params: dict, body: dict) -> dict:
    t.sql(f"UPDATE slots SET is_booked = 1 WHERE id = {int(params['slot_id'])}")
    t.sql("INSERT INTO notifications (user_id, text, is_read, created_at) VALUES "
          f"(1, 'Your visit is booked for July 23. Note: {body['note']}', 0, '2026-07-23 00:00:00')")
    return {"ok": True}


def test_learns_parameterised_template_and_leaves_no_trace(tmp_path: Path):
    db = build(tmp_path / "clone.db")
    routes = {"GET /api/openapi.json": OPENAPI, "POST /api/slots/{slot_id}/book": book, "POST /api/noop": {"ok": True}}
    client = CloneClient("fake", LocalTransport(str(db), routes))
    before = snapshot(db, ["slots", "notifications", "dbchangelog"])
    learner = Learner(client, {"table": "users", "key": "id", "id": 1}, NOW)
    result = learner.learn()

    assert snapshot(db, ["slots", "notifications", "dbchangelog"]) == before  # every call undone
    [tpl] = result["templates"]
    assert tpl["endpoint"] == "POST /api/slots/{slot_id}/book"
    assert tpl["inputs"]["slot_id"]["table"] == "slots"
    upd, ins = tpl["steps"]
    assert upd["op"] == "UPDATE" and upd["values"] == {"is_booked": 1}
    assert upd["where"] == {"id": "{input.slot_id}"}
    assert ins["op"] == "INSERT" and ins["table"] == "notifications"
    assert ins["values"]["id"] == "{new_id}" and ins["values"]["user_id"] == "{actor}"
    assert ins["values"]["text"] == "{text}" and ins["values"]["created_at"] == "{now}"
    assert ins["formats"]["created_at"] == "%Y-%m-%d %H:%M:%S"
    assert tpl["sql"][0] == 'UPDATE "slots" SET "is_booked" = 1 WHERE "id" = {input.slot_id}'
    assert [s["endpoint"] for s in result["skipped"]] == ["POST /api/noop"]
    assert "changed nothing" in result["skipped"][0]["reason"]
