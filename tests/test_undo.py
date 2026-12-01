from __future__ import annotations

from pathlib import Path

import pytest

from world_driver.client import CloneClient, LocalTransport
from world_driver.sqlutil import escape_binds, lit
from world_driver.undo import Writer, revert

from .fakeclone import build, snapshot

TABLES = ["users", "providers", "slots", "appointments", "notifications", "messages", "dbchangelog"]


@pytest.fixture()
def db(tmp_path: Path) -> Path:
    return build(tmp_path / "clone.db")


@pytest.fixture()
def client(db: Path) -> CloneClient:
    c = CloneClient("fake", LocalTransport(str(db)))
    yield c
    c.close()


def test_escape_binds_only_touches_bind_like_colons():
    assert escape_binds("SELECT 'a :b c'") == "SELECT 'a \\:b c'"
    assert escape_binds("SELECT '12:30', 'x::y', 'http://h'") == "SELECT '12:30', 'x::y', 'http://h'"


def test_literals():
    assert lit(None) == "NULL" and lit(True) == "1" and lit(3) == "3" and lit(1.5) == "1.5"
    assert lit("it's") == "'it''s'"
    assert lit({"b": 1, "a": [1]}) == "'{\"a\":[1],\"b\":1}'"


def test_writer_labels_only_its_own_rows_and_revert_restores_everything(client: CloneClient, db: Path):
    before = snapshot(db, TABLES)
    start = client.marker()

    # An "agent" change that happens before our write: must keep its trigger author.
    client.execute("UPDATE notifications SET is_read = 0 WHERE id = 1")

    w = Writer(client, "patient-2")
    w.update("slots", client.rowids("slots", "id = 100"), {"is_booked": 1})
    w.insert("notifications", {"id": 2, "user_id": 1, "text": "Ada :ok booked", "is_read": 0,
                               "created_at": "2026-07-23 00:00:00"})
    w.insert("messages", {"id": "M9", "author_id": 2, "body": "new", "created_at": "2026-07-23 00:00:01"})
    w.delete("slots", client.rowids("slots", "id = 102"))
    mine = w.finish()

    authors = {(c.table, c.op): c.author for c in client.since(start)}
    assert authors[("notifications", "UPDATE")] == "System Trigger"
    assert {c.author for c in mine} == {"world:patient-2"}
    assert {(c.table, c.op) for c in mine} == {("slots", "UPDATE"), ("notifications", "INSERT"),
                                                ("messages", "INSERT"), ("slots", "DELETE")}
    assert client.scalar("SELECT text FROM notifications WHERE id = 2") == "Ada :ok booked"

    result = revert(client, client.since(start))
    assert result.errors == [] and result.reverted == 5
    assert snapshot(db, TABLES) == before
    assert client.marker() == start


def test_revert_reinserts_deleted_row_without_integer_pk(client: CloneClient, db: Path):
    before = snapshot(db, TABLES)
    start = client.marker()
    client.execute("DELETE FROM messages WHERE id = 'M1'")
    revert(client, client.since(start))
    assert snapshot(db, TABLES) == before
