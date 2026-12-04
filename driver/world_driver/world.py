"""world.yaml: write the generated section (keeping a person's `overrides:` block verbatim), load the effective world.

Effective world = pack chain (generic <- category) + generated + overrides:
- `overrides.processes.<name>` patches a generated process (e.g. `{enabled: false}`, `{rate: 30}`);
- `overrides.add` appends whole processes;
- `overrides.refresh`, `overrides.clock`, `overrides.agent`, `overrides.pack` replace the generated value.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from .registry import PACKS_DIR, ROOT, SCHEMA_PATH, CloneEntry

HEADER = """\
# World for {clone}. `generated:` is rewritten by `wd init`; edit `overrides:` instead (it is always kept).
# Effective world = packs/{pack}.yaml (+ the packs it extends) + generated + overrides.
"""

OVERRIDES_TEMPLATE = """\
overrides:
  # processes:                 # patch a generated process by name
  #   take:appointment_slots.is_booked: {rate: 20}
  #   drift:providers.rating: {enabled: true}
  # add: []                    # extra processes, same shape as generated ones
  # dynamic_tasks: []          # task ids whose protected rows may change
  processes: {}
"""

_OVERRIDES_LINE = re.compile(r"^overrides:", re.M)


def world_path(entry: CloneEntry) -> Path:
    return entry.dir / "world.yaml"


def set_process_override(entry: CloneEntry, name: str, patch: dict[str, Any]) -> dict[str, Any]:
    """Patch one process in the `overrides:` block (the person's part of world.yaml, kept by every `wd init`), e.g.
    {"enabled": true} to turn on a process init left off. The generated part is kept byte for byte."""
    path = world_path(entry)
    text = path.read_text()
    m = _OVERRIDES_LINE.search(text)
    head, tail = (text[:m.start()], text[m.start():]) if m else (text.rstrip("\n") + "\n\n", OVERRIDES_TEMPLATE)
    over = (yaml.safe_load(tail) or {}).get("overrides") or {}
    procs = over.setdefault("processes", {}) or {}
    over["processes"] = procs
    procs[name] = {**(procs.get(name) or {}), **patch}
    path.write_text(head + yaml.safe_dump({"overrides": over}, sort_keys=False, allow_unicode=True, width=120))
    validate(path)
    return procs[name]


def write_generated(entry: CloneEntry, generated: dict[str, Any]) -> Path:
    path = world_path(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    overrides_text = OVERRIDES_TEMPLATE
    if path.exists():
        text = path.read_text()
        m = _OVERRIDES_LINE.search(text)
        if m:
            overrides_text = text[m.start():]
    pack = generated.get("category") or "generic"
    existing = yaml.safe_load(overrides_text) or {}
    pack = (existing.get("overrides") or {}).get("pack") or pack
    body = yaml.safe_dump({"clone": entry.name, "extends": f"packs/{pack}.yaml", "generated": generated},
                          sort_keys=False, allow_unicode=True, width=120)
    path.write_text(HEADER.format(clone=entry.name, pack=pack) + body + "\n" + overrides_text)
    validate(path)
    return path


def validate(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text())
    jsonschema.validate(data, json.loads(SCHEMA_PATH.read_text()))
    return data


def load_pack(name: str) -> dict[str, Any]:
    """A pack merged over the packs it extends."""
    path = PACKS_DIR / f"{name}.yaml"
    pack = yaml.safe_load(path.read_text()) or {}
    parent = pack.get("extends")
    return deep_merge(load_pack(parent), pack) if parent else pack


def deep_merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


@dataclass
class World:
    clone: str
    pack: dict[str, Any]
    generated: dict[str, Any]
    overrides: dict[str, Any]
    processes: list[dict[str, Any]]
    sha256: str

    @property
    def agent(self) -> dict[str, Any] | None:
        return self.overrides.get("agent") or self.generated.get("agent")

    @property
    def clock(self) -> dict[str, Any]:
        return deep_merge(self.generated.get("clock") or {}, self.overrides.get("clock") or {})

    @property
    def refresh(self) -> str:
        return self.overrides.get("refresh") or self.generated.get("refresh") or "focus"

    @property
    def actors(self) -> list[dict[str, Any]]:
        return self.generated.get("actors") or []

    def process(self, name: str) -> dict[str, Any]:
        for p in self.processes:
            if p["name"] == name:
                return p
        raise KeyError(f"no process {name!r} (known: {', '.join(p['name'] for p in self.processes)})")

    def enabled(self) -> list[dict[str, Any]]:
        return [p for p in self.processes if p.get("enabled")]


def load_world(entry: CloneEntry) -> World:
    path = world_path(entry)
    if not path.exists():
        raise FileNotFoundError(f"{path.relative_to(ROOT)} not found: run `wd init {entry.name}` first")
    raw = path.read_text()
    data = validate(path)
    generated = data["generated"]
    overrides = data.get("overrides") or {}
    pack = load_pack(Path(data["extends"]).stem)
    patches = overrides.get("processes") or {}
    procs = []
    for p in generated.get("processes", []):
        procs.append(deep_merge(p, patches.get(p["name"], {})))
    procs.extend(copy.deepcopy(overrides.get("add") or []))
    # Readiness results (wd check) disable processes that failed, unless a person re-enabled them.
    readiness = entry.dir / "readiness.json"
    if readiness.exists():
        failed = {r["process"] for r in json.loads(readiness.read_text()).get("results", [])
                  if r.get("status") == "fail"}
        for p in procs:
            if p["name"] in failed and "enabled" not in patches.get(p["name"], {}):
                p["enabled"] = False
                p["disabled_by"] = "readiness check"
    return World(entry.name, pack, generated, overrides, procs, hashlib.sha256(raw.encode()).hexdigest())
