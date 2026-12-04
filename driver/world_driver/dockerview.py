"""Docker view: a clone as long-lived containers you can open, watch and run tasks against (dashboard: Clones → Docker).

One compose project per clone, `sw-<clone slug>`, with three containers:
  app    the clone's own production image, built with its own Dockerfile (website + API behind nginx on port 80) from
         the sandbox copy's committed code and the data the clone's tasks were written for (the task branch's data.db).
         It has its own address (localhost:4xxx, e.g. 4111 beside the Mac copy's 3111), so the Mac copy keeps running
         untouched. A task run or evaluation picks where it runs ("runs_on": mac by default, or docker): docker_entry()
         is the same clone with the Docker copy's url, and every run reaches the app only through that url.
  proxy  the live-update proxy (`wd proxy`) from the world image: pages opened through it update in place when the
         world changes the data they show.
  world  a live world (`wd run --mode live`) from the world image, off until started (compose profile "world"). Its run
         records go to this repo's runs/ (mounted), so the dashboard shows it like any live world; its log (each event)
         is the container's log.
Stopping removes the containers and the app's data volume: the next start begins again from the image's data, like a
Harbor trial. Images stay (an unchanged clone or driver reuses its image).

The repos in ../dynamic-rl are never touched: the build context is `git archive` of the sandbox copy, and the data comes
from `git show` (read-only). Ports are bound to 127.0.0.1 only. No LLM runs inside the containers (the world's text
comes from data and templates) and no secret is passed in.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import tarfile
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import yaml

from . import harbor as harbor_mod
from .registry import CLONES_DIR, ROOT, RUNS_DIR, CloneEntry

VIEW = ROOT / "exports" / "docker"
LABEL = "scaler-worlds.view"
PROXY_IN = 9080  # the proxy's port inside its container
PROXY_PORTS = range(9200, 9300)  # host ports for Docker proxies (the Mac proxies use 9100-9199)
APP_PORTS = range(4100, 5000)  # host ports for Docker copies of clones (the Mac copies use 3xxx and 8xxx)
SERVICES = ("app", "proxy", "world")

Log = Callable[[str], None]


def slug(name: str) -> str:
    return harbor_mod.slug(name)


def project(entry: CloneEntry) -> str:
    return f"sw-{slug(entry.name)}"


def folder(entry: CloneEntry) -> Path:
    return VIEW / slug(entry.name)


def compose_path(entry: CloneEntry) -> Path:
    return folder(entry) / "compose.yaml"


def web_port(entry: CloneEntry) -> int:
    u = urlparse(entry.url)
    return u.port or (443 if u.scheme == "https" else 80)


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.2)
        return s.connect_ex(("127.0.0.1", port)) != 0


def _box(entry: CloneEntry) -> Path:
    return ROOT / ".sandboxes" / entry.name


def _git(box: Path, *args: str) -> str:
    return subprocess.run(["git", "--no-optional-locks", "-C", str(box), *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def docker_ok() -> tuple[bool, str]:
    """(available, why not). Docker Desktop must be running."""
    try:
        r = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True, text=True,
                           timeout=15)
    except FileNotFoundError:
        return False, "the docker command is not installed"
    except subprocess.TimeoutExpired:
        return False, "docker did not answer within 15 s"
    if r.returncode != 0:
        return False, "Docker is not running (start Docker Desktop)"
    return True, ""


# ── images ─────────────────────────────────────────────────────────────────

def _db_ref(entry: CloneEntry) -> str:
    """The git ref whose backend/data/data.db the app starts with: the task branch, else the repo's HEAD."""
    return entry.sandbox_ref or "HEAD"


def _db_id(entry: CloneEntry) -> str:
    """A short id of the app's starting data: the git blob, or a hash of the repo's local data.db (`seed_db`)."""
    if entry.seed_db and not entry.sandbox_ref:
        import hashlib

        h = hashlib.sha256()
        with open(str(entry.seed_db), "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    return subprocess.run(["git", "--no-optional-locks", "-C", str(entry.repo_path), "rev-parse",
                           f"{_db_ref(entry)}:backend/data/data.db"], capture_output=True, text=True).stdout.strip()


def site_tag(entry: CloneEntry) -> str:
    """Tagged by the sandbox's commit and the data blob, so an unchanged clone reuses its image."""
    box = _box(entry)
    if not (box / ".git").exists():
        raise RuntimeError(f"no sandbox copy for {entry.name}: start its sandbox once (Clones → Start) to create it")
    commit = _git(box, "rev-parse", "HEAD")
    if entry.seed_db and not entry.sandbox_ref and not Path(str(entry.seed_db)).exists():
        raise RuntimeError(f"{entry.seed_db} does not exist: run `pnpm reset` in the repo to create it")
    blob = _db_id(entry)
    if not blob:
        raise RuntimeError(f"{entry.name}: {_db_ref(entry)} has no backend/data/data.db in git (set seed_db in "
                           "clones.yaml to use the repo's local data.db)")
    return f"scaler-worlds/site-{slug(entry.name)}:{commit[:12]}-{blob[:8]}"


def site_context(entry: CloneEntry, log: Log = print) -> Path:
    """The whole repo at the sandbox copy's HEAD (git archive, so local edits and build output are left out) with the
    task data in backend/data/data.db. The clone's own Dockerfile builds it unchanged."""
    box = _box(entry)
    if subprocess.run(["git", "-C", str(box), "cat-file", "-e", "HEAD:Dockerfile"], capture_output=True).returncode:
        raise RuntimeError(f"{entry.name} has no Dockerfile in its repo, so it cannot run in Docker")
    d = folder(entry) / "site"
    if d.exists():
        subprocess.run(["rm", "-rf", str(d)], check=True)
    d.mkdir(parents=True)
    log(f"build context: git archive of {box.name} at {_git(box, 'rev-parse', '--short', 'HEAD')}")
    proc = subprocess.Popen(["git", "-C", str(box), "archive", "--format=tar", "HEAD", ".",
                             ":(exclude)backend/data/data.db"], stdout=subprocess.PIPE)
    with tarfile.open(fileobj=proc.stdout, mode="r|") as tf:
        tf.extractall(d, filter="data")
    if proc.wait() != 0:
        raise RuntimeError("git archive failed")
    if entry.seed_db and not entry.sandbox_ref:
        db = harbor_mod.seed_bytes(entry)
        where = f"{entry.seed_db} (the repo's local data.db)"
    else:
        db = subprocess.run(["git", "--no-optional-locks", "-C", str(entry.repo_path), "show",
                             f"{_db_ref(entry)}:backend/data/data.db"], check=True, capture_output=True).stdout
        where = f"{_db_ref(entry)} backend/data/data.db"
    (d / "backend" / "data").mkdir(parents=True, exist_ok=True)
    (d / "backend" / "data" / "data.db").write_bytes(db)
    log(f"app data: {where} ({len(db) / 1e6:.1f} MB)")
    return d


def _stream(cmd: list[str], log: Log, env: dict[str, str] | None = None, cwd: Path | None = None) -> None:
    log("$ " + " ".join(cmd))
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=cwd,
                            env={**os.environ, **(env or {})})
    for line in proc.stdout:  # type: ignore[union-attr]
        log(line.rstrip())
    if proc.wait() != 0:
        raise RuntimeError(f"{cmd[0]} {cmd[1] if len(cmd) > 1 else ''} exited with {proc.returncode}")


def build_site(entry: CloneEntry, log: Log = print) -> str:
    tag = site_tag(entry)
    if harbor_mod._image_id(tag):
        log(f"app image: {tag} (reused)")
        return tag
    ctx = site_context(entry, log)
    log("building the clone's own image (website + API); the first build takes several minutes")
    _stream(["docker", "build", "--progress=plain", "-t", tag, str(ctx)], log, env={"DOCKER_BUILDKIT": "1"})
    subprocess.run(["rm", "-rf", str(ctx)], check=False)  # the image has it; the context is large
    log(f"app image: {tag}")
    return tag


def build_world(entry: CloneEntry, log: Log = print) -> str:
    """The same world image Harbor uses (same context and tag scheme), without touching Harbor's images.json."""
    ctx = harbor_mod.world_context(entry)
    tag = f"scaler-worlds/world-{slug(entry.name)}:{harbor_mod._dir_hash(ctx)[:12]}"
    if harbor_mod._image_id(tag):
        log(f"world image: {tag} (reused)")
    else:
        _stream(["docker", "build", "--progress=plain", "-t", tag, str(ctx)], log)
        log(f"world image: {tag}")
    return tag


# ── the compose project ─────────────────────────────────────────────────────

def world_command(entry: CloneEntry, busy: float = 1.0, seed: int | None = None, unprotected: bool = True) -> list[str]:
    cmd = ["wd", "run", entry.name, "--mode", "live", "--busy", str(float(busy)), "--no-llm-text"]
    if unprotected:
        cmd.append("--unprotected")
    if seed is not None:
        cmd += ["--seed", str(int(seed))]
    return cmd


def compose_spec(entry: CloneEntry, site: str, world: str, app_port: int, proxy_port: int,
                 world_cmd: list[str] | None = None) -> dict[str, Any]:
    """The compose file (pure: no docker calls). Mounts: the generated clones.yaml/llm.yaml, the clone's world folder
    (world.yaml, templates) and, for the world, runs/ (its records)."""
    d = folder(entry)
    labels = {LABEL: entry.name}
    conf = [f"{d / 'clones.yaml'}:/wd/clones.yaml:ro", f"{d / 'llm.yaml'}:/wd/llm.yaml:ro"]
    healthy = {"app": {"condition": "service_healthy"}}
    return {
        "name": project(entry),
        "services": {
            "app": {
                "image": site,
                "ports": [f"127.0.0.1:{app_port}:80"],
                "healthcheck": {"test": ["CMD-SHELL", "curl -fsS http://localhost/health || exit 1"],
                                "interval": "3s", "timeout": "5s", "retries": 100, "start_period": "20s"},
                "labels": {**labels, f"{LABEL}.role": "app"},
            },
            "proxy": {
                "image": world, "init": True,
                "command": ["wd", "proxy", entry.name, "--port", str(PROXY_IN)],
                "environment": {"WD_BIND_HOST": "0.0.0.0"},
                "ports": [f"127.0.0.1:{proxy_port}:{PROXY_IN}"],
                "volumes": conf + [f"{CLONES_DIR / entry.name}:/wd/clones/{entry.name}:ro"],
                "depends_on": healthy,
                "labels": {**labels, f"{LABEL}.role": "proxy"},
            },
            "world": {
                "image": world, "init": True, "profiles": ["world"],
                "command": world_cmd or world_command(entry),
                "environment": {"WD_CONTAINER": f"{project(entry)}-world"},
                "volumes": conf + [f"{CLONES_DIR / entry.name}:/wd/clones/{entry.name}", f"{RUNS_DIR}:/wd/runs"],
                "depends_on": healthy,
                "stop_grace_period": "10s",
                "labels": {**labels, f"{LABEL}.role": "world"},
            },
        },
    }


def write_files(entry: CloneEntry, spec: dict[str, Any]) -> Path:
    d = folder(entry)
    d.mkdir(parents=True, exist_ok=True)
    (d / "clones.yaml").write_text(yaml.safe_dump({entry.name: {
        "url": "http://app:80", "repo_path": "/nonexistent", "pack": entry.pack, "auth": entry.auth,
        "agent_user_id": entry.agent_user_id}}, sort_keys=False))
    (d / "llm.yaml").write_text("# no LLM inside the Docker view: the world's text comes from data and templates\n"
                                "provider: none\n")
    path = compose_path(entry)
    path.write_text("# Generated by the World Driver's Docker view (dockerview.py); rewritten on every start.\n"
                    + yaml.safe_dump(spec, sort_keys=False))
    return path


def _compose(entry: CloneEntry, *args: str) -> list[str]:
    return ["docker", "compose", "-f", str(compose_path(entry)), "--profile", "world", *args]


# ── state ──────────────────────────────────────────────────────────────────

def _labels(raw: str) -> dict[str, str]:
    out = {}
    for part in (raw or "").split(","):
        k, _, v = part.partition("=")
        if k:
            out[k.strip()] = v.strip()
    return out


def parse_ps(lines: str) -> dict[str, dict[str, dict[str, Any]]]:
    """`docker ps -a --format '{{json .}}'` lines → {clone: {role: container}}."""
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for line in lines.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            c = json.loads(line)
        except json.JSONDecodeError:
            continue
        lab = _labels(c.get("Labels", ""))
        clone, role = lab.get(LABEL), lab.get(f"{LABEL}.role")
        if not clone or role not in SERVICES:
            continue
        status = c.get("Status") or ""
        health = ("healthy" if "(healthy)" in status else "starting" if "health: starting" in status
                  else "unhealthy" if "(unhealthy)" in status else None)
        out.setdefault(clone, {})[role] = {"name": c.get("Names"), "id": c.get("ID"), "image": c.get("Image"),
                                           "state": c.get("State"), "status": status, "health": health,
                                           "ports": c.get("Ports"), "running": c.get("State") == "running"}
    return out


def containers() -> dict[str, dict[str, dict[str, Any]]]:
    """Every Docker-view container on this machine, by clone and role (one docker call)."""
    try:
        r = subprocess.run(["docker", "ps", "-a", "--filter", f"label={LABEL}", "--format", "{{json .}}"],
                           capture_output=True, text=True, timeout=10)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return {}
    return parse_ps(r.stdout) if r.returncode == 0 else {}


def _ports(entry: CloneEntry) -> dict[str, int]:
    """The host ports in this clone's compose file: {"app": …, "proxy": …} ({} before its first start)."""
    path = compose_path(entry)
    if not path.exists():
        return {}
    try:
        spec = yaml.safe_load(path.read_text()) or {}
        app = spec["services"]["app"]["ports"][0]
        proxy = spec["services"]["proxy"]["ports"][0]
        return {"app": int(str(app).split(":")[1]), "proxy": int(str(proxy).split(":")[1])}
    except (KeyError, IndexError, ValueError, TypeError):
        return {}


def _taken_by_others(entry: CloneEntry) -> set[int]:
    """Host ports other clones' Docker copies were given (running or not), so two copies never share one."""
    out: set[int] = set()
    for p in VIEW.glob("*/compose.yaml"):
        if p == compose_path(entry):
            continue
        try:
            spec = yaml.safe_load(p.read_text()) or {}
            for svc in (spec.get("services") or {}).values():
                for port in svc.get("ports") or []:
                    out.add(int(str(port).split(":")[1]))
        except (OSError, ValueError, TypeError, IndexError, yaml.YAMLError):
            continue
    return out


def preferred_app_port(entry: CloneEntry) -> int:
    """4000 + the Mac port's last three digits (3111 → 4111, 8121 → 4121), kept inside APP_PORTS."""
    p = 4000 + web_port(entry) % 1000
    return p if p in APP_PORTS else p + 100


def pick_ports(entry: CloneEntry, running: bool) -> tuple[int, int]:
    """(app, proxy) host ports: the ones this clone had (if still free, or its containers hold them), else free ones."""
    old = _ports(entry)
    taken = _taken_by_others(entry)

    def ok(p: int | None, rng: range) -> bool:
        return bool(p) and p in rng and p not in taken and (running or port_free(p))

    app = old.get("app") if ok(old.get("app"), APP_PORTS) else None
    if app is None:
        pref = preferred_app_port(entry)
        app = next(p for p in [pref, *APP_PORTS] if ok(p, APP_PORTS))
    proxy = old.get("proxy") if ok(old.get("proxy"), PROXY_PORTS) else next(p for p in PROXY_PORTS if ok(p, PROXY_PORTS))
    return app, proxy


def docker_entry(entry: CloneEntry) -> CloneEntry:
    """The same clone, reached at its Docker copy's address (runs_on="docker"). Raises unless that copy is up."""
    from dataclasses import replace

    s = status(entry)
    if not s["up"]:
        raise RuntimeError(f"{entry.name} has no Docker copy running; start it on the clone's page (Docker → Start)")
    if not s["ready"]:
        raise RuntimeError(f"{entry.name}'s Docker copy is still starting; wait until it is healthy")
    return replace(entry, url=s["web_url"], runs_on="docker")


def status(entry: CloneEntry, all_containers: dict[str, dict[str, dict[str, Any]]] | None = None) -> dict[str, Any]:
    cs = (containers() if all_containers is None else all_containers).get(entry.name, {})
    ports = _ports(entry)
    app = cs.get("app") or {}
    world = cs.get("world") or {}
    proxy = cs.get("proxy") or {}
    return {
        "project": project(entry), "compose": str(compose_path(entry)) if compose_path(entry).exists() else None,
        "services": cs, "up": bool(app.get("running")), "ready": app.get("health") == "healthy",
        "world_running": bool(world.get("running")), "proxy_running": bool(proxy.get("running")),
        "web_url": f"http://localhost:{ports['app']}" if ports.get("app") else None,
        "mac_url": entry.url,
        "proxy_url": f"http://localhost:{ports['proxy']}" if ports.get("proxy") and proxy.get("running") else None,
        "ports": ports,
    }


# ── actions ────────────────────────────────────────────────────────────────

def up(entry: CloneEntry, log: Log = print, wait_s: float = 600) -> dict[str, Any]:
    """Build (or reuse) the images and start app + proxy. Refuses while something else answers on the address."""
    ok, why = docker_ok()
    if not ok:
        raise RuntimeError(why)
    cur = status(entry)
    site = build_site(entry, log)
    world = build_world(entry, log)
    app_port, proxy_port = pick_ports(entry, running=cur["up"])
    log(f"Docker copy address: http://localhost:{app_port} (the Mac copy stays on {entry.url}); "
        f"live proxy: http://localhost:{proxy_port}")
    path = write_files(entry, compose_spec(entry, site, world, app_port, proxy_port))
    _stream(_compose(entry, "up", "-d", "app", "proxy"), log)
    log("waiting for the app to become healthy (its website and API answer)…")
    t0 = time.time()
    while time.time() - t0 < wait_s:
        s = status(entry)
        if s["ready"]:
            log(f"app ready after {time.time() - t0:.0f} s: website and API at {s['web_url']}")
            log(f"live proxy: {s['proxy_url'] or 'starting'}")
            return s
        app = (s["services"] or {}).get("app") or {}
        if app and not app.get("running"):
            raise RuntimeError(f"the app container stopped ({app.get('status')}); see its log")
        time.sleep(2)
    raise RuntimeError(f"the app did not become healthy within {wait_s:.0f} s; see its log ({path})")


def down(entry: CloneEntry, log: Log = print) -> dict[str, Any]:
    """Stop and remove the containers, the network and the app's data volume (the next start is fresh)."""
    if not compose_path(entry).exists():
        raise RuntimeError(f"{entry.name} has never run in Docker")
    _stream(_compose(entry, "down", "-v", "--remove-orphans"), log)
    return status(entry)


def world_up(entry: CloneEntry, busy: float = 1.0, seed: int | None = None, unprotected: bool = True,
             log: Log = print) -> dict[str, Any]:
    s = status(entry)
    if not s["up"]:
        raise RuntimeError(f"{entry.name} is not running in Docker; start it first")
    spec = yaml.safe_load(compose_path(entry).read_text())
    spec["services"]["world"]["command"] = world_command(entry, busy, seed, unprotected)
    write_files(entry, spec)
    _stream(_compose(entry, "up", "-d", "--force-recreate", "world"), log)
    return status(entry)


def world_down(entry: CloneEntry, log: Log = print) -> dict[str, Any]:
    _stream(_compose(entry, "rm", "-s", "-f", "world"), log)
    return status(entry)


def logs(entry: CloneEntry, service: str, tail: int = 200) -> list[str]:
    if service not in SERVICES:
        raise ValueError(f"service must be one of {', '.join(SERVICES)}")
    c = (status(entry)["services"] or {}).get(service)
    if not c:
        return []
    r = subprocess.run(["docker", "logs", "--tail", str(int(tail)), c["name"]], capture_output=True, text=True,
                       timeout=15)
    return (r.stdout + r.stderr).splitlines()[-tail:]
