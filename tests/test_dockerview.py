"""Docker view: the compose file it writes and how it reads `docker ps` (no Docker needed)."""

from __future__ import annotations

import json

from world_driver import dockerview as dv
from world_driver import metrics
from world_driver.registry import CLONES_DIR, RUNS_DIR, CloneEntry


def _entry(url: str = "http://localhost:3111") -> CloneEntry:
    from pathlib import Path

    return CloneEntry(name="rl_x@tasks", url=url, repo_path=Path("/nonexistent"), pack="health", auth="none",
                      agent_user_id=None, sandbox_ref="refs/remotes/origin/atomic-feature-tasks/x")


def test_compose_spec_publishes_only_on_localhost_and_keeps_the_world_off():
    e = _entry()
    spec = dv.compose_spec(e, "site:1", "world:1", 3111, 9201)
    assert spec["name"] == "sw-rl-x-tasks"
    svc = spec["services"]
    assert svc["app"]["ports"] == ["127.0.0.1:3111:80"]  # the clone's usual address, this machine only
    assert svc["proxy"]["ports"] == ["127.0.0.1:9201:9080"]
    assert svc["proxy"]["environment"] == {"WD_BIND_HOST": "0.0.0.0"}
    assert svc["world"]["profiles"] == ["world"]  # not started by `up app proxy`
    assert "--no-llm-text" in svc["world"]["command"] and "--unprotected" in svc["world"]["command"]
    assert svc["world"]["environment"] == {"WD_CONTAINER": "sw-rl-x-tasks-world"}  # no secrets passed in
    assert f"{RUNS_DIR}:/wd/runs" in svc["world"]["volumes"]
    assert f"{CLONES_DIR / e.name}:/wd/clones/{e.name}:ro" in svc["proxy"]["volumes"]
    for name in ("proxy", "world"):
        assert svc[name]["depends_on"] == {"app": {"condition": "service_healthy"}}
    for name, s in svc.items():
        assert s["labels"][dv.LABEL] == e.name and s["labels"][dv.LABEL + ".role"] == name


def test_world_command_options():
    e = _entry()
    assert dv.world_command(e, 3, 7, False) == ["wd", "run", "rl_x@tasks", "--mode", "live", "--busy", "3.0",
                                                "--no-llm-text", "--seed", "7"]


def test_web_port_from_the_clone_url():
    assert dv.web_port(_entry("http://localhost:3111")) == 3111
    assert dv.web_port(_entry("http://127.0.0.1:8121")) == 8121


def test_parse_ps_groups_by_clone_and_role():
    lines = "\n".join(json.dumps(x) for x in [
        {"Names": "sw-rl-x-tasks-app-1", "ID": "a1", "Image": "site:1", "State": "running",
         "Status": "Up 2 minutes (healthy)", "Labels": f"{dv.LABEL}=rl_x@tasks,{dv.LABEL}.role=app,other=1"},
        {"Names": "sw-rl-x-tasks-world-1", "ID": "w1", "Image": "world:1", "State": "exited",
         "Status": "Exited (0) 5 seconds ago", "Labels": f"{dv.LABEL}=rl_x@tasks,{dv.LABEL}.role=world"},
        {"Names": "unrelated", "ID": "u", "Image": "x", "State": "running", "Status": "Up", "Labels": "a=b"},
    ]) + "\nnot json\n"
    out = dv.parse_ps(lines)
    assert set(out) == {"rl_x@tasks"}
    assert out["rl_x@tasks"]["app"]["running"] and out["rl_x@tasks"]["app"]["health"] == "healthy"
    assert not out["rl_x@tasks"]["world"]["running"]


def test_status_without_containers():
    s = dv.status(_entry(), {})
    assert not s["up"] and not s["world_running"] and s["proxy_url"] is None
    assert s["web_url"] is None and s["mac_url"] == "http://localhost:3111"  # the Mac copy keeps its own address


def test_the_docker_copy_gets_its_own_address_beside_the_mac_copy():
    assert dv.preferred_app_port(_entry("http://localhost:3111")) == 4111
    assert dv.preferred_app_port(_entry("http://127.0.0.1:8121")) == 4121
    assert dv.preferred_app_port(_entry("http://localhost:3050")) == 4150  # kept inside 4100-4999


def test_docker_entry_needs_a_running_copy(monkeypatch):
    import pytest

    monkeypatch.setattr(dv, "containers", lambda: {})
    with pytest.raises(RuntimeError, match="no Docker copy"):
        dv.docker_entry(_entry())


def test_docker_entry_points_runs_at_the_docker_copy(monkeypatch):
    e = _entry()
    monkeypatch.setattr(dv, "status", lambda _e, _c=None: {"up": True, "ready": True, "web_url": "http://localhost:4111"})
    d = dv.docker_entry(e)
    assert (d.url, d.runs_on, d.name) == ("http://localhost:4111", "docker", e.name)
    assert e.url == "http://localhost:3111" and e.runs_on == "mac"  # the registry entry is unchanged


def test_a_container_world_counts_as_live_while_its_status_is_fresh(tmp_path, monkeypatch):
    import datetime as dt

    monkeypatch.setattr(metrics, "RUNS_DIR", tmp_path)
    now = dt.datetime.now(dt.timezone.utc)
    for name, container, age in (("fresh", "sw-x-world", 1), ("stale", "sw-x-world", 60), ("mac", None, 1)):
        d = tmp_path / name
        d.mkdir()
        (d / "status.json").write_text(json.dumps({
            "clone": name, "pid": 999999999, "container": container,
            "updated_wall": (now - dt.timedelta(seconds=age)).isoformat()}))
    live = {s["clone"] for s in metrics.live_engines()}
    assert live == {"fresh"}  # the stale container is gone; the Mac one's pid is not alive
