"""Paths, the clone registry (clones.yaml) and the local .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .client import CloneClient

ROOT = Path(os.environ.get("WD_ROOT") or Path(__file__).resolve().parents[2])
PACKS_DIR = ROOT / "packs"
CLONES_DIR = ROOT / "clones"
RUNS_DIR = ROOT / "runs"
SCHEMA_PATH = ROOT / "schema" / "world.schema.json"


@dataclass(frozen=True)
class CloneEntry:
    name: str
    url: str
    repo_path: Path
    pack: str | None
    auth: Any
    agent_user_id: Any
    sandbox_ref: str | None = None  # a task sandbox runs this git ref's code and data (e.g. an atomic branch)
    turbopack: bool = False  # the sandbox runs `next dev --turbopack` (for a clone whose webpack dev build breaks)
    runs_on: str = "mac"  # "docker": the same clone's Docker copy (dockerview.docker_entry), with its own url
    seed_db: str | None = None  # the repo's local data.db, for a repo whose data is not in git (read-only copy)

    @property
    def repo(self) -> str:
        """The repo name: "rl_zocdoc@tasks" is a sandbox variant of rl_zocdoc."""
        return self.name.split("@", 1)[0]

    @property
    def dir(self) -> Path:
        return CLONES_DIR / self.name


def load_registry(path: Path | None = None) -> dict[str, CloneEntry]:
    path = path or ROOT / "clones.yaml"
    raw = yaml.safe_load(path.read_text()) or {}
    out = {}
    for name, entry in raw.items():
        entry = entry or {}
        repo = Path(entry.get("repo_path") or f"../dynamic-rl/{name.split('@', 1)[0]}")
        out[name] = CloneEntry(
            name=name,
            url=str(entry["url"]).rstrip("/"),
            repo_path=(path.parent / repo).resolve() if not repo.is_absolute() else repo,
            pack=entry.get("pack"),
            auth=entry.get("auth", "none"),
            agent_user_id=entry.get("agent_user_id"),
            sandbox_ref=entry.get("sandbox_ref"),
            turbopack=bool(entry.get("turbopack", False)),
            seed_db=str((path.parent / entry["seed_db"]).resolve()) if entry.get("seed_db") else None,
        )
    return out


def entry(name: str) -> CloneEntry:
    reg = load_registry()
    if name not in reg:
        raise KeyError(f"{name} is not in clones.yaml (known: {', '.join(sorted(reg))})")
    return reg[name]


def client_for(name: str) -> CloneClient:
    e = entry(name)
    return CloneClient.http(name, e.url, e.auth)


def client_of(e: CloneEntry) -> CloneClient:
    """A client for this entry's own url: the same as client_for(e.name) for a registry entry, and the Docker copy's
    address for an entry from dockerview.docker_entry."""
    return CloneClient.http(e.name, e.url, e.auth)


def load_env(path: Path | None = None) -> None:
    """Load KEY=VALUE lines from the gitignored .env into the environment (existing env wins). Never echoes."""
    path = path or ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


import contextlib  # noqa: E402
import fcntl  # noqa: E402


@contextlib.contextmanager
def clone_lock(name: str):
    """One user of a clone's database at a time, across processes (the dashboard's queue, CLI jobs, scripts):
    an exclusive advisory lock on state/locks/<clone>.lock, held for one task run (or one read of the app's
    state). Waits until it is free."""
    path = ROOT / "state" / "locks" / f"{name}.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)

