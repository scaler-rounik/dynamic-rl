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

    @property
    def dir(self) -> Path:
        return CLONES_DIR / self.name


def load_registry(path: Path | None = None) -> dict[str, CloneEntry]:
    path = path or ROOT / "clones.yaml"
    raw = yaml.safe_load(path.read_text()) or {}
    out = {}
    for name, entry in raw.items():
        entry = entry or {}
        repo = Path(entry.get("repo_path") or f"../dynamic-rl/{name}")
        out[name] = CloneEntry(
            name=name,
            url=str(entry["url"]).rstrip("/"),
            repo_path=(path.parent / repo).resolve() if not repo.is_absolute() else repo,
            pack=entry.get("pack"),
            auth=entry.get("auth", "none"),
            agent_user_id=entry.get("agent_user_id"),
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
