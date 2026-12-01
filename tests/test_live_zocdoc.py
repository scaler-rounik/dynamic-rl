"""Against a running Zocdoc sandbox (scripts/sandbox.sh rl_zocdoc 8101 3101). Skipped when it is not up."""

from __future__ import annotations

import httpx
import pytest

from world_driver.registry import client_for, entry
from world_driver.undo import Writer, revert


def _up() -> bool:
    try:
        return httpx.get(entry("rl_zocdoc").url + "/api/health", timeout=3).status_code == 200
    except (httpx.HTTPError, KeyError):
        return False


pytestmark = pytest.mark.skipif(not _up(), reason="rl_zocdoc sandbox is not running")


def test_book_slot_and_notify_then_undo():
    c = client_for("rl_zocdoc")
    start = c.marker()
    slot = c.query("SELECT rowid AS r, id, provider_id FROM appointment_slots "
                   "WHERE slot_date >= '2026-07-23' AND is_booked = 0 ORDER BY slot_date, id LIMIT 1")[0]
    next_id = int(c.scalar("SELECT COALESCE(MAX(id), 0) + 1 FROM notifications"))
    text = f"test {next_id}: your 10:30 visit with slot {slot['id']} moved"

    w = Writer(c, "test-patient")
    w.update("appointment_slots", [slot["r"]], {"is_booked": 1})
    w.insert("notifications", {"id": next_id, "user_id": 1, "text": text, "is_read": 0,
                               "created_at": "2026-07-23 00:00:00.000000", "icon": "message", "link": "/patient"})
    mine = w.finish()
    assert {(m.table, m.op, m.author) for m in mine} == {
        ("appointment_slots", "UPDATE", "world:test-patient"), ("notifications", "INSERT", "world:test-patient")}

    shown = c.get("/api/patient/notifications").json()
    assert shown[0]["text"] == text and shown[0]["is_read"] is False

    result = revert(c, c.since(start))
    assert result.errors == []
    assert c.marker() == start
    assert c.scalar(f"SELECT is_booked FROM appointment_slots WHERE id = {slot['id']}") == 0
    assert all(n["text"] != text for n in c.get("/api/patient/notifications").json())
