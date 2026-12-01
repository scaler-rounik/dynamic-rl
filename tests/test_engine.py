from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

import pytest

from world_driver import engine as engine_mod
from world_driver import registry, runs
from world_driver.client import CloneClient, LocalTransport
from world_driver.discovery import Discovery
from world_driver.engine import Engine, build_schedule
from world_driver.registry import CloneEntry
from world_driver.world import load_world, write_generated

from .fakeclone import build, snapshot
from .test_discovery import OPENAPI, fake_repo  # noqa: F401  (fixture)

START = dt.datetime(2026, 7, 23, 14, 0, tzinfo=dt.timezone.utc)
TABLES = ["slots", "appointments", "notifications", "messages", "dbchangelog"]


@pytest.fixture()
def setup(tmp_path: Path, fake_repo: Path, monkeypatch: pytest.MonkeyPatch):  # noqa: F811
    monkeypatch.setattr(registry, "CLONES_DIR", tmp_path / "clones")
    monkeypatch.setattr(engine_mod, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(runs, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    db = build(tmp_path / "clone.db")
    # more open slots so a 3-hour episode has something to take
    import sqlite3
    conn = sqlite3.connect(db)
    conn.executemany("INSERT INTO slots VALUES (?, 10, '2026-07-24', 0)", [(i,) for i in range(200, 260)])
    conn.commit()
    conn.execute("DELETE FROM dbchangelog")
    conn.commit()
    conn.close()
    client = CloneClient("rl_fake", LocalTransport(str(db), {"GET /api/openapi.json": OPENAPI}))
    entry = CloneEntry("rl_fake", "http://fake", fake_repo, "health", "none", None)
    write_generated(entry, Discovery(entry, client).run())
    return entry, client, db


def test_same_seed_same_schedule(setup):
    entry, client, _ = setup
    world = load_world(entry)
    a = build_schedule(world, 42, START, 0, 6 * 3600)
    b = build_schedule(world, 42, START, 0, 6 * 3600)
    c = build_schedule(world, 43, START, 0, 6 * 3600)
    assert a == b and a and a != c
    assert all(x["t"] <= y["t"] for x, y in zip(a, a[1:]))


def test_episode_is_deterministic_replayable_and_resettable(setup):
    entry, client, db = setup
    world = load_world(entry)
    before = snapshot(db, TABLES)

    def episode() -> Engine:
        eng = Engine(entry, world, client, mode="episode", seed=42, duration=3 * 3600, start=START, instant=True,
                     log=lambda _m: None)
        eng.summary = eng.run()
        return eng

    first = episode()
    assert first.summary["world_changes"] > 0 and first.summary["events"].get("failed", 0) == 0
    authors = {c.author for c in client.since(first.start_marker)}
    assert authors and all(a.startswith("world:") for a in authors)  # every driver row labelled
    after_first = snapshot(db, TABLES[:-1])
    runs.reset_run(first.run_id, client, everything=True)
    assert snapshot(db, TABLES) == before

    second = episode()
    assert second.summary["checksums"] == first.summary["checksums"]
    assert snapshot(db, TABLES[:-1]) == after_first

    result = runs.replay(second.run_id, client)
    assert result["mismatched_events"] == 0 and result["matches_recorded_checksums"] is True
    runs.reset_run(second.run_id, client, everything=True)
    assert snapshot(db, TABLES) == before

    meta = json.loads((Path(second.run_dir) / "meta.json").read_text())
    assert meta["seed"] == 42 and meta["start_marker"] == 0 and meta["world_sha256"] == world.sha256
    assert (Path(second.run_dir) / "schedule.jsonl").read_text().strip()


def test_no_key_mode_has_no_talk_and_uses_seed_text(setup):
    entry, client, _ = setup
    world = load_world(entry)
    assert not os.environ.get("OPENAI_API_KEY")
    assert all(p["kind"] != "talk" for p in world.processes)
    eng = Engine(entry, world, client, mode="episode", seed=7, duration=3 * 3600, start=START, instant=True,
                 record=False, log=lambda _m: None)
    proc = world.process("arrival:messages")
    rec = eng.fire(proc, START, "arrival:messages#t")
    assert rec["status"] == "ok"
    assert rec["text"]["body"]["source"] == "seed_reuse"
    assert rec["actor"].startswith("user-")


def test_a_failing_observer_never_stops_the_run(setup):
    entry, client, _ = setup
    world = load_world(entry)
    eng = Engine(entry, world, client, mode="episode", seed=5, duration=2 * 3600, start=START, instant=True,
                 record=False, log=lambda _m: None)

    def broken(_rec: dict) -> None:
        raise KeyError("value")

    summary = eng.run(on_event=broken)
    assert sum(summary["events"].values()) > 0
