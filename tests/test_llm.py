from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest

from world_driver import engine as engine_mod
from world_driver import llm as llm_mod
from world_driver import registry
from world_driver.client import CloneClient, LocalTransport
from world_driver.discovery import Discovery
from world_driver.engine import Engine
from world_driver.llm import LLMClient, LLMConfig, LLMWriter, parse_action
from world_driver.registry import CloneEntry
from world_driver.world import load_world, write_generated

from .fakeclone import add_chat, build
from .test_discovery import OPENAPI, fake_repo  # noqa: F401  (fixture)

START = dt.datetime(2026, 7, 23, 14, 0, tzinfo=dt.timezone.utc)


class FakeLLM:
    """Records requests; answers like the provider would."""

    def __init__(self, answer: str):
        self.answer = answer
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, url: str, body: dict, headers: dict) -> dict:
        self.calls.append((url, body))
        if "anthropic" in url:
            return {"content": [{"type": "text", "text": self.answer}]}
        return {"choices": [{"message": {"content": self.answer}}]}


def cfg(provider: str = "openai") -> LLMConfig:
    return LLMConfig(provider=provider, model="m", base_url="https://llm.example/v1", key_env="WD_TEST_KEY")


def test_parse_action_is_strict():
    assert parse_action('{"action": "reply", "args": {"text": "hi"}, "reason": "x"}', ["reply", "none"])["action"] == "reply"
    assert parse_action('sure! {"action": "none", "args": {}}', ["reply", "none"])["action"] == "none"
    for bad in [None, "", "no json", '{"action": "dance"}', '{"action": "reply", "args": "x"}', "{broken"]:
        assert parse_action(bad, ["reply", "none"]) is None


def test_client_formats_and_never_logs_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("WD_TEST_KEY", "sekret-123")
    for provider in ("openai", "anthropic"):
        fake = FakeLLM('{"action": "none", "args": {}}')
        log = tmp_path / f"{provider}.jsonl"
        out = LLMClient(cfg(provider), log, transport=fake).complete("sys", "user", purpose="t")
        assert out == '{"action": "none", "args": {}}'
        url, body = fake.calls[0]
        assert body["temperature"] == 0
        assert url.endswith("/messages" if provider == "anthropic" else "/chat/completions")
        assert "sekret-123" not in log.read_text() and json.loads(log.read_text())["response"] == out


def test_failure_means_no_answer(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("WD_TEST_KEY", "k")

    def boom(url: str, body: dict, headers: dict) -> dict:
        raise TimeoutError("slow")

    assert LLMClient(cfg(), transport=boom).complete("s", "u") is None


def test_no_key_means_no_llm(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert llm_mod.load_config() is None


def test_writer_caches_by_seed_and_event(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("WD_TEST_KEY", "k")
    fake = FakeLLM('{"action": "write", "args": {"text": "Lovely staff, short wait."}}')
    world = type("W", (), {"clone": "rl_fake"})()
    w = LLMWriter(world, LLMClient(cfg(), transport=fake), tmp_path / "cache.json")
    w.seed, w.event_id = 42, "arrival:x#w0.1"
    import random
    assert w("reviews", "body", {"actor": "reviewer-1"}, random.Random(1)) == "Lovely staff, short wait."
    assert w("reviews", "body", {"actor": "reviewer-1"}, random.Random(2)) == "Lovely staff, short wait."
    assert len(fake.calls) == 1  # second time from the cache
    again = LLMWriter(world, LLMClient(cfg(), transport=FakeLLM("{}")), tmp_path / "cache.json")
    again.seed, again.event_id = 42, "arrival:x#w0.1"
    assert again("reviews", "body", {}, random.Random(3)) == "Lovely staff, short wait."


@pytest.fixture()
def chat(tmp_path: Path, fake_repo: Path, monkeypatch: pytest.MonkeyPatch):  # noqa: F811
    monkeypatch.setattr(registry, "CLONES_DIR", tmp_path / "clones")
    monkeypatch.setattr(engine_mod, "RUNS_DIR", tmp_path / "runs")
    db = add_chat(build(tmp_path / "clone.db"))
    client = CloneClient("rl_fake", LocalTransport(str(db), {"GET /api/openapi.json": OPENAPI}))
    entry = CloneEntry("rl_fake", "http://fake", fake_repo, "chat", "none", None)
    return entry, client, db


def test_talk_is_discovered_but_off_without_key(chat, monkeypatch: pytest.MonkeyPatch):
    entry, client, _ = chat
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    talk = next(p for p in Discovery(entry, client).run()["processes"] if p["kind"] == "talk")
    assert talk["name"] == "talk:chat_messages" and talk["enabled"] is False
    assert talk["params"]["containers"] == [{"column": "conv_id", "membership": {
        "table": "conv_members", "container": "conv_id", "person": "user_id", "person_table": "users"}}]
    assert talk["params"]["mentions"] == {"table": "chat_mentions", "message": "message_id", "person": "user_id"}


def test_talk_replies_to_dm_and_mention_seeing_only_their_conversation(chat, monkeypatch: pytest.MonkeyPatch):
    entry, client, _ = chat
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(llm_mod, "load_config", lambda path=None: LLMConfig("openai", "m", "https://x/v1", "OPENAI_API_KEY"))
    monkeypatch.setattr(engine_mod, "SETTLE_S", 0.0)
    write_generated(entry, Discovery(entry, client).run())
    world = load_world(entry)
    assert world.process("talk:chat_messages")["enabled"] is True
    fake = FakeLLM('{"action": "reply", "args": {"text": "On it, will send it after lunch."}, "reason": "asked"}')
    writer = LLMWriter(world, LLMClient(LLMConfig("openai", "m", "https://x/v1", "OPENAI_API_KEY"), transport=fake))
    eng = Engine(entry, world, client, mode="episode", seed=3, duration=600, start=START, instant=False,
                 llm=writer, log=lambda _m: None)
    # The agent (user 1) writes a DM to user 2, and a channel message mentioning user 3.
    client.execute("INSERT INTO chat_messages VALUES ('CM6', 'DM12', 1, 'can you send me the slides?', '2026-07-23 14:00:00')")
    client.execute("INSERT INTO chat_messages VALUES ('CM7', 'CGEN', 1, '@Third can you check the build?', '2026-07-23 14:00:10')")
    client.execute("INSERT INTO chat_mentions VALUES (1, 'CM7', 3)")
    assert eng._talk(0.0) == []                      # replies are queued with the pack's delay
    assert sorted(x["person"] for x in eng.pending_talk) == [2, 3]
    records = eng._talk(10_000.0)                    # ... and fire once due
    assert [r["status"] for r in records] == ["ok", "ok"]
    replies = client.query("SELECT conv_id, user_id, text FROM chat_messages WHERE id NOT IN ('CM1','CM2','CM3','CM4','CM5','CM6','CM7') ORDER BY conv_id")
    assert replies == [{"conv_id": "CGEN", "user_id": 3, "text": "On it, will send it after lunch."},
                       {"conv_id": "DM12", "user_id": 2, "text": "On it, will send it after lunch."}]
    authors = {r["author"] for r in client.query("SELECT author FROM dbchangelog WHERE details LIKE '%\"table\":\"chat_messages\"%'")}
    assert authors == {"System Trigger", "world:user-2", "world:user-3"}
    dm_prompt = next(body["messages"][1]["content"] for _u, body in fake.calls if "slides" in body["messages"][1]["content"])
    assert "deploy is done" not in dm_prompt       # the DM partner cannot see the channel
    system = fake.calls[0][1]["messages"][0]["content"]
    assert "Never mention tasks, tests" in system and '"action"' in system


def test_talk_can_react_instead_of_replying(chat, monkeypatch: pytest.MonkeyPatch):
    entry, client, _ = chat
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(llm_mod, "load_config", lambda path=None: LLMConfig("openai", "m", "https://x/v1", "OPENAI_API_KEY"))
    monkeypatch.setattr(engine_mod, "SETTLE_S", 0.0)
    write_generated(entry, Discovery(entry, client).run())
    world = load_world(entry)
    reacts = world.process("talk:chat_messages")["params"]["reactions"]
    assert reacts["table"] == "chat_reactions" and set(reacts["values"]) == {":tada:", ":eyes:"}
    fake = FakeLLM('{"action": "react", "args": {"emoji": ":tada:"}, "reason": "they asked for a reaction"}')
    writer = LLMWriter(world, LLMClient(LLMConfig("openai", "m", "https://x/v1", "OPENAI_API_KEY"), transport=fake))
    eng = Engine(entry, world, client, mode="episode", seed=4, duration=600, start=START, log=lambda _m: None,
                 llm=writer)
    client.execute("INSERT INTO chat_messages VALUES ('CM8', 'DM12', 1, 'react if you are in :wave:', '2026-07-23 14:00:00')")
    eng._talk(0.0)
    [rec] = eng._talk(10_000.0)
    assert rec["status"] == "ok" and rec["text"]["reaction"]["value"] == ":tada:"
    assert client.query("SELECT user_id, value FROM chat_reactions WHERE message_id = 'CM8'") == [
        {"user_id": 2, "value": ":tada:"}]
    assert "react" in fake.calls[0][1]["messages"][0]["content"]  # the choice was offered


def test_arrival_author_is_a_member_of_the_conversation(chat, monkeypatch: pytest.MonkeyPatch):
    entry, client, _ = chat
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    write_generated(entry, Discovery(entry, client).run())
    world = load_world(entry)
    proc = world.process("arrival:chat_messages")
    assert proc["params"]["containers"][0]["membership"]["table"] == "conv_members"
    eng = Engine(entry, world, client, mode="episode", seed=9, duration=600, start=START, record=False,
                 log=lambda _m: None)
    import copy
    dm = copy.deepcopy(proc)
    dm.setdefault("target", {})["where"] = "conv_id = 'DM12'"  # only the agent (1) and user 2 are in this DM
    for i in range(6):
        rec = eng.fire(dm, START, f"dm#{i}")
        assert rec["status"] == "ok" and rec["actor"] == "user-2", rec
    authors = {r["user_id"] for r in client.query("SELECT user_id FROM chat_messages WHERE conv_id = 'DM12' AND "
                                                  "id NOT IN ('CM1', 'CM5')")}
    assert authors == {2}


def test_person_name_comes_through_the_user_link_not_the_workspace(tmp_path: Path):
    import sqlite3
    from types import SimpleNamespace

    from world_driver.processes import Context
    db = tmp_path / "m.db"
    con = sqlite3.connect(db)
    con.executescript("""
        CREATE TABLE workspaces (id TEXT PRIMARY KEY, name TEXT);
        CREATE TABLE users (id TEXT PRIMARY KEY, name TEXT, email TEXT, displayName TEXT);
        CREATE TABLE members (id TEXT PRIMARY KEY, workspaceId TEXT REFERENCES workspaces(id),
                              userId TEXT REFERENCES users(id), title TEXT);
        INSERT INTO workspaces VALUES ('w1', 'TechStart Inc');
        INSERT INTO users VALUES ('u1', 'Jennifer Boyle', 'jb@example.com', '');
        INSERT INTO members VALUES ('m1', 'w1', 'u1', 'Product Manager');
    """)
    con.commit()
    con.close()
    ctx = SimpleNamespace(c=CloneClient("rl_fake", LocalTransport(str(db), {})))
    # Slack's shape: the workspace link comes first and has a "name"; the user's displayName is empty.
    assert Context.display_names_for(ctx, "members", "m1") == "Jennifer Boyle"


def test_arrivals_copy_only_what_real_people_wrote(chat, monkeypatch: pytest.MonkeyPatch):
    """New messages are modelled on, and take text from, rows real people wrote: never the world's own earlier rows
    (which snowballs into the busiest conversation) and never the agent's words."""
    entry, client, _ = chat
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    write_generated(entry, Discovery(entry, client).run())
    world = load_world(entry)
    proc = world.process("arrival:chat_messages")
    eng = Engine(entry, world, client, mode="episode", seed=11, duration=600, start=START, record=False,
                 log=lambda _m: None)
    import copy
    dm = copy.deepcopy(proc)
    dm.setdefault("target", {})["where"] = "conv_id = 'DM12'"
    for i in range(12):
        assert eng.fire(dm, START, f"dm#{i}")["status"] == "ok"
    originals = {r["text"] for r in client.query("SELECT text FROM chat_messages WHERE id IN ('CM1', 'CM2', 'CM4')")}
    agent_words = {r["text"] for r in client.query("SELECT text FROM chat_messages WHERE id IN ('CM3', 'CM5')")}
    new = [r["text"] for r in client.query("SELECT text FROM chat_messages WHERE id NOT IN ('CM1', 'CM2', 'CM3', 'CM4', 'CM5')")]
    assert len(new) == 12 and set(new) <= originals and not set(new) & agent_words
