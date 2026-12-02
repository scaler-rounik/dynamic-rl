"""Talk in a Signal-shaped app: a direct chat stores its other person on the conversation row (no member rows),
the agent's own messages are "outgoing", and a message carries the same instant in several time columns."""

from __future__ import annotations

import datetime as dt
import sqlite3
from pathlib import Path

import pytest

from world_driver import engine as engine_mod
from world_driver import llm as llm_mod
from world_driver import registry
from world_driver.client import CloneClient, LocalTransport
from world_driver.discovery import Discovery
from world_driver.engine import Engine
from world_driver.llm import LLMClient, LLMConfig, LLMWriter
from world_driver.processes import Outcome, addressed, talk
from world_driver.registry import CloneEntry
from world_driver.undo import Writer
from world_driver.world import load_world, write_generated

from .fakeclone import add_chat, build, trigger_sql
from .test_discovery import OPENAPI, fake_repo  # noqa: F401  (fixture)
from .test_llm import FakeLLM

START = dt.datetime(2026, 7, 23, 14, 0, tzinfo=dt.timezone.utc)
DIRECT = """
CREATE TABLE conversations (id VARCHAR(12) PRIMARY KEY, type TEXT, contact_id INTEGER REFERENCES users(id),
  last_message_text TEXT, last_message_timestamp INTEGER, last_message_author_id INTEGER, unread_count INTEGER);
CREATE TABLE conversation_members (id INTEGER PRIMARY KEY, conversation_id VARCHAR(12) NOT NULL REFERENCES conversations(id),
  user_id INTEGER NOT NULL REFERENCES users(id));
CREATE TABLE dm_messages (id VARCHAR(16) PRIMARY KEY, conversation_id VARCHAR(12) NOT NULL REFERENCES conversations(id),
  author_id INTEGER NOT NULL REFERENCES users(id), type TEXT NOT NULL, body TEXT NOT NULL, timestamp INTEGER,
  sent_at INTEGER NOT NULL, received_at INTEGER, quote_message_id VARCHAR(16) REFERENCES dm_messages(id));
INSERT INTO conversations VALUES ('D2', 'direct', 2, 'see you', 1784800000000, 2, 0), ('G1', 'group', NULL, NULL, NULL, NULL, 0);
INSERT INTO conversation_members VALUES (1, 'G1', 1), (2, 'G1', 2), (3, 'G1', 3);
INSERT INTO dm_messages VALUES ('M1', 'D2', 2, 'incoming', 'see you', 1784800000000, 1784800000000, 1784800000000, NULL),
  ('M2', 'D2', 1, 'outgoing', 'bye', 1784800060000, 1784800060000, 1784800060000, 'M1');
"""
PROC = {"name": "talk:dm_messages", "kind": "talk", "table": "dm_messages", "enabled": True,
        "params": {"author": "author_id", "author_table": "users", "text": "body", "created": "sent_at",
                   "containers": [{"column": "conversation_id", "membership": {
                       "table": "conversation_members", "container": "conversation_id", "person": "user_id",
                       "person_table": "users"}}]},
        "actor": {"table": "users", "others": True}}


@pytest.fixture()
def direct(tmp_path: Path, fake_repo: Path, monkeypatch: pytest.MonkeyPatch):  # noqa: F811
    monkeypatch.setattr(registry, "CLONES_DIR", tmp_path / "clones")
    monkeypatch.setattr(engine_mod, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(llm_mod, "load_config", lambda path=None: LLMConfig("openai", "m", "https://x/v1",
                                                                         "OPENAI_API_KEY"))
    db = add_chat(build(tmp_path / "clone.db"))
    conn = sqlite3.connect(db)
    conn.executescript(DIRECT)
    for table in ("conversations", "conversation_members", "dm_messages"):
        cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
        for op in ("INSERT", "UPDATE", "DELETE"):
            conn.executescript(trigger_sql(table, cols, op))
    conn.execute("DELETE FROM dbchangelog")
    conn.commit()
    conn.close()
    client = CloneClient("rl_fake", LocalTransport(str(db), {"GET /api/openapi.json": OPENAPI}))
    entry = CloneEntry("rl_fake", "http://fake", fake_repo, "chat", "none", None)
    write_generated(entry, Discovery(entry, client).run())
    world = load_world(entry)
    eng = Engine(entry, world, client, mode="episode", seed=5, duration=600, start=START, record=False,
                 log=lambda _m: None)
    return eng, client, world


def test_direct_chat_without_member_rows_is_addressed_and_answered_like_an_incoming_message(direct):
    eng, client, world = direct
    client.execute("INSERT INTO dm_messages VALUES ('M3', 'D2', 1, 'outgoing', 'how are you?', 1784890000000, "
                   "1784890000000, 1784890000000, 'M1')")
    msg = client.query("SELECT * FROM dm_messages WHERE id = 'M3'")[0]
    assert addressed(PROC, eng.ctx, msg) == [2]            # the conversation row's contact, no member rows
    group_msg = {**msg, "conversation_id": "G1"}
    assert addressed(PROC, eng.ctx, group_msg) == []       # three people: not a direct message

    fake = FakeLLM('{"action": "reply", "args": {"text": "doing well, you?"}, "reason": "asked"}')
    writer = LLMWriter(world, LLMClient(LLMConfig("openai", "m", "https://x/v1", "OPENAI_API_KEY"), transport=fake))
    w = Writer(client, "world:user-2")
    row = talk(PROC, eng.ctx, w, START, Outcome(), msg, 2, writer)
    w.finish()
    got = client.query(f"SELECT * FROM dm_messages WHERE id = '{row['id']}'")[0]
    assert got["author_id"] == 2 and got["body"] == "doing well, you?" and got["conversation_id"] == "D2"
    assert got["type"] == "incoming"                      # shaped like Sofia's own messages, not the agent's
    assert got["quote_message_id"] is None                # not quoting what the agent quoted
    assert got["timestamp"] == got["sent_at"] == got["received_at"] != 1784800000000  # one instant, now
    convo = client.query("SELECT * FROM conversations WHERE id = 'D2'")[0]
    assert convo["last_message_text"] == "doing well, you?" and convo["last_message_author_id"] == 2
    assert convo["last_message_timestamp"] == got["sent_at"] and convo["unread_count"] == 1
