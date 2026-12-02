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
from types import SimpleNamespace

from world_driver.engine import Engine, build_schedule
from world_driver.llm import LLMClient, LLMConfig, LLMWriter
from world_driver.processes import Outcome, addressed, addressing, talk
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
  author_id INTEGER NOT NULL REFERENCES users(id), type TEXT NOT NULL, body TEXT, timestamp INTEGER,
  sent_at INTEGER NOT NULL, received_at INTEGER, quote_message_id VARCHAR(16) REFERENCES dm_messages(id), poll TEXT);
INSERT INTO conversations VALUES ('D2', 'direct', 2, 'see you', 1784800000000, 2, 0), ('G1', 'group', NULL, NULL, NULL, NULL, 0);
INSERT INTO conversation_members VALUES (1, 'G1', 1), (2, 'G1', 2), (3, 'G1', 3);
INSERT INTO dm_messages VALUES ('M1', 'D2', 2, 'incoming', 'see you', 1784800000000, 1784800000000, 1784800000000, NULL, NULL),
  ('M2', 'D2', 1, 'outgoing', 'bye', 1784800060000, 1784800060000, 1784800060000, 'M1', NULL),
  ('M0', 'G1', 3, 'incoming', NULL, 1784700000000, 1784700000000, 1784700000000, NULL,
   '{"question": "Lunch?", "options": ["yes", "no"], "allow_multiple": false, "votes": [{"from_id": 2, "from_name": "B", "option_indexes": [0], "voted_at": 1784700001000}], "terminated_at": null}');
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
                   "1784890000000, 1784890000000, 'M1', NULL)")
    msg = client.query("SELECT * FROM dm_messages WHERE id = 'M3'")[0]
    assert addressed(PROC, eng.ctx, msg) == [2]            # the conversation row's contact, no member rows
    group_msg = {**msg, "conversation_id": "G1"}
    assert addressing(PROC, eng.ctx, group_msg) == ([2, 3], "group")  # a small group: its members may respond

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


def test_group_poll_gets_a_vote_shaped_like_the_stored_ones(direct):
    eng, client, world = direct
    poll = ('{"question": "react to this", "options": ["A", "B"], "allow_multiple": true, "votes": '
            '[{"from_id": 1, "from_name": "You", "option_indexes": [0], "voted_at": 1784890000000}], "terminated_at": null}')
    client.execute("INSERT INTO dm_messages VALUES ('P1', 'G1', 1, 'outgoing', NULL, 1784890000000, 1784890000000, "
                   f"1784890000000, NULL, '{poll}')")
    msg = client.query("SELECT * FROM dm_messages WHERE id = 'P1'")[0]
    assert addressing(PROC, eng.ctx, msg) == ([2, 3], "group")
    fake = FakeLLM('{"action": "vote", "args": {"choices": [2]}, "reason": "I like B"}')
    writer = LLMWriter(world, LLMClient(LLMConfig("openai", "m", "https://x/v1", "OPENAI_API_KEY"), transport=fake))
    w = Writer(client, "world:user-3")
    talk(PROC, eng.ctx, w, START, Outcome(), msg, 3, writer, broadcast=True)
    w.finish()
    prompt = fake.calls[0][1]["messages"][1]["content"]
    assert "[poll: react to this | options: 1) A; 2) B" in prompt and '"vote"' in fake.calls[0][1]["messages"][0]["content"]
    import json
    votes = json.loads(client.scalar("SELECT poll FROM dm_messages WHERE id = 'P1'"))["votes"]
    assert len(votes) == 2 and votes[1]["from_id"] == 3 and votes[1]["option_indexes"] == [1]
    assert votes[1]["voted_at"] > 10 ** 12 and isinstance(votes[1]["from_name"], str)
    assert client.scalar("SELECT COUNT(*) FROM dm_messages WHERE conversation_id = 'G1'") == 2  # a vote, no new message


def test_closed_poll_offers_no_vote(direct):
    eng, client, world = direct
    poll = '{"question": "q", "options": ["A"], "votes": [], "terminated_at": 1784890000000}'
    client.execute("INSERT INTO dm_messages VALUES ('P2', 'G1', 1, 'outgoing', NULL, 1784890000000, 1784890000000, "
                   f"1784890000000, NULL, '{poll}')")
    msg = client.query("SELECT * FROM dm_messages WHERE id = 'P2'")[0]
    fake = FakeLLM('{"action": "none", "args": {}, "reason": "-"}')
    writer = LLMWriter(world, LLMClient(LLMConfig("openai", "m", "https://x/v1", "OPENAI_API_KEY"), transport=fake))
    try:
        talk(PROC, eng.ctx, Writer(client, "world:user-3"), START, Outcome(), msg, 3, writer, broadcast=True)
    except Exception:
        pass
    assert '"vote"' not in fake.calls[0][1]["messages"][0]["content"]


def test_night_is_quiet_but_never_dead():
    proc = {"name": "arrival:x", "kind": "arrival", "table": "x"}
    night = [0.0] * 6 + [1.0] * 18  # nobody at all from 00:00 to 06:00
    world = SimpleNamespace(pack={"activity": night, "rates": {"arrival": 60}, "timezone_offset_hours": 0},
                            enabled=lambda: [proc], generated={})
    start = dt.datetime(2026, 7, 23, 0, 0, tzinfo=dt.timezone.utc)
    events = build_schedule(world, 7, start, 0, 6 * 3600)
    assert 15 <= len(events) <= 120   # ~0.2 of the peak rate instead of nothing
    world.pack["activity_floor"] = 0.0
    assert build_schedule(world, 7, start, 0, 6 * 3600) == []


def test_llm_writes_the_next_message_of_the_conversation_and_only_prose(direct):
    import random

    from world_driver.processes import _conversation_context

    eng, client, world = direct
    proc = {"name": "arrival:dm_messages", "kind": "arrival", "table": "dm_messages",
            "text": {"source": "seed_reuse", "columns": ["body"]},
            "params": {"created": "sent_at", "containers": PROC["params"]["containers"]}}
    vars_: dict = {}
    _conversation_context(eng.ctx, proc, "dm_messages", {"conversation_id": "D2", "author_id": 2},
                          {"table": "users", "column": "author_id"}, vars_)
    assert vars_["conversation"][-1].endswith(": bye") and vars_["author_name"]
    fake = FakeLLM('{"action": "write", "args": {"text": "see you tomorrow then"}}')
    writer = LLMWriter(world, LLMClient(LLMConfig("openai", "m", "https://x/v1", "OPENAI_API_KEY"), transport=fake))
    writer.seed, writer.event_id = 1, "e1"
    eng.ctx.text.llm, eng.ctx.text.prefer_llm = writer, True
    out = eng.ctx.text.write({"source": "seed_reuse"}, "dm_messages", "body", {**vars_, "now": START},
                             random.Random(1), avoid="see you there")
    assert out == ("see you tomorrow then", "llm")
    prompt = fake.calls[0][1]["messages"][1]["content"]
    assert ": bye" in prompt and "Write the next message" in prompt
    # a code is not prose: it is reused, never sent to the LLM
    assert eng.ctx.text.write({"source": "seed_reuse"}, "dm_messages", "type", {}, random.Random(1),
                              avoid="incoming")[1] == "seed_reuse"
    assert len(fake.calls) == 1


def test_arrival_models_on_a_plain_message_never_repeating_a_poll(direct):
    from world_driver.processes import _extras, arrival

    eng, client, world = direct
    poll = '{"question": "Where?", "options": ["A", "B"], "votes": [], "terminated_at": null}'
    rows = []
    for i in range(40):  # one message in 8 is a poll: rare, as in a real chat
        p, body = (f"'{poll}'", "NULL") if i % 8 == 0 else ("NULL", f"'msg {i}'")
        t = 1784900000000 + i * 1000
        rows.append(f"('A{i}', 'G1', {2 + i % 2}, 'incoming', {body}, {t}, {t}, {t}, NULL, {p})")
    client.execute(f"INSERT INTO dm_messages VALUES {', '.join(rows)}")
    assert "poll" in _extras(eng.ctx, "dm_messages")
    proc = {"name": "arrival:dm_messages", "kind": "arrival", "table": "dm_messages",
            "text": {"source": "seed_reuse", "columns": ["body"]},
            "params": {"created": "sent_at", "containers": PROC["params"]["containers"]},
            "actor": {"table": "users", "column": "author_id", "others": True}}
    for n in range(30):
        w = Writer(client, f"world:arrival-{n}")
        row = arrival(proc, eng.ctx, w, START, Outcome(), lambda _k: 2)
        w.finish()
        assert client.scalar(f"SELECT poll FROM dm_messages WHERE id = '{row['id']}'") is None
