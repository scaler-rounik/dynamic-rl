from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from world_driver import registry
from world_driver.client import CloneClient, LocalTransport
from world_driver.discovery import Discovery
from world_driver.registry import CloneEntry
from world_driver.world import load_world, write_generated

from .fakeclone import build

OPENAPI = {"openapi": "3.1.0", "paths": {"/api/patient/appointments": {"get": {}},
                                         "/api/booking/drafts": {"post": {}}}}


@pytest.fixture()
def fake_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "rl_fake"
    (repo / "backend" / "app").mkdir(parents=True)
    (repo / "frontend" / "lib").mkdir(parents=True)
    (repo / "config.yaml").write_text(yaml.safe_dump(
        {"apps": {"fake": {"login": {"user_id": 1}, "reference_current_timestamp": "2026-07-23T00:00:00Z"}}}))
    (repo / "backend" / "app" / "datetime_override.py").write_text("def utcnow(): return frozen\n")
    (repo / "backend" / "app" / "models.py").write_text(
        'class Appointment(Base):\n    __tablename__ = "appointments"\n\n'
        'def cancel(a: Appointment):\n    a.status = "cancelled"\n\n\n\n\n\n\n\n'
        'def unrelated(item):\n    item.status = "done"\n')
    (repo / "frontend" / "lib" / "swr.ts").write_text("export const x = useSWR(key, fetcher)\n")
    return repo


@pytest.fixture()
def disc(tmp_path: Path, fake_repo: Path) -> Discovery:
    db = build(tmp_path / "clone.db")
    client = CloneClient("rl_fake", LocalTransport(str(db), {"GET /api/openapi.json": OPENAPI}))
    entry = CloneEntry("rl_fake", "http://fake", fake_repo, None, "none", None)
    return Discovery(entry, client)


def test_classifies_building_blocks(disc: Discovery):
    g = disc.run()
    assert g["agent"]["table"] == "users" and g["agent"]["id"] == 1
    assert g["clock"]["mode"] == "frozen" and g["clock"]["anchor"] == "2026-07-23T00:00:00Z"
    assert g["refresh"] == "focus"
    assert g["category"] in ("health", "generic")  # a thin fake vocabulary may not be a clear winner
    b = g["blocks"]
    assert {"table": "slots", "column": "is_booked", "kind": "flag", "free": 0, "taken": 1} in b["resource"]
    lc = next(x for x in b["lifecycle"] if x["table"] == "appointments")
    assert lc["values"] == ["upcoming"] and lc["code_values"] == ["cancelled"]  # "done" belongs to another model
    assert any(x["table"] == "appointments" and x["column"] == "price" for x in b["quantity"])
    assert {x["column"] for x in b["time_window"] if x["table"] == "appointments"} == {"scheduled_at"}
    assert {a["table"] for a in b["actor"]} >= {"users", "providers"}


def test_maps_blocks_to_processes(disc: Discovery):
    procs = {p["name"]: p for p in disc.run()["processes"]}
    take = procs["take:slots.is_booked"]
    assert take["enabled"] and take["params"] == {"set": {"is_booked": 1}}
    assert take["actor"] == {"table": "users", "others": True}  # another user exists, so a real row acts
    cancel = procs["cancel:appointments.status"]
    assert cancel["params"] == {"set": {"status": "cancelled"}}
    assert cancel["actor"] == {"column": "provider_id", "table": "providers"}
    assert procs["cascade:notifications<-cancel:appointments.status"]["params"]["owner"] == {"user_id": "{target.user_id}"}
    msg = procs["arrival:messages"]
    assert msg["actor"] == {"column": "author_id", "table": "users", "others": True}


def test_regeneration_keeps_overrides(disc: Discovery, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(registry, "CLONES_DIR", tmp_path / "clones")
    entry = CloneEntry("rl_fake", "http://fake", disc.repo, "health", "none", None)
    disc.entry = entry  # pack: health, as a clones.yaml entry would say
    path = write_generated(entry, disc.run())
    text = path.read_text()
    custom = ("overrides:\n  # my note: slower slot taking\n  processes:\n"
              "    take:slots.is_booked: {rate: 3, enabled: false}\n  dynamic_tasks: [task-1]\n")
    path.write_text(text[:text.index("\noverrides:") + 1] + custom)

    write_generated(entry, disc.run())  # regenerate
    again = path.read_text()
    assert again.endswith(custom)
    world = load_world(entry)
    take = world.process("take:slots.is_booked")
    assert take["rate"] == 3 and take["enabled"] is False
    assert world.overrides["dynamic_tasks"] == ["task-1"]
    assert world.pack["rates"]["take"] == 40  # health pack over generic
