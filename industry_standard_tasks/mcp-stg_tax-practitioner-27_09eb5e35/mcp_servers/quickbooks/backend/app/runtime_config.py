"""Runtime configuration loader — the single reader for config.yaml.

The mounted config.yaml is the one external configuration interface: read once at
startup, validated against config.schema.json, applied to the app. This module is
the ONLY place that parses config.yaml; the backend, the MCP server, and
docker/start.sh all import it.

Resolution order (first that exists wins):
  1. $RUNTIME_CONFIG_PATH       explicit override (tests / local docker)
  2. /mnt/voyager/config.yaml   what the orchestrator mounts at runtime
  3. <repo>/config.yaml         the delivered default (dev, build.sh, baked image)

Missing file -> {} (built-in defaults, so the app still boots). Present but
invalid -> load_config() raises (fail fast).

Runtime *behavior* lives here (config.yaml); build/deploy metadata (AWS account,
ECR repo, version) stays in app.config, read by the shell scripts.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

APP_ROOT = Path(__file__).resolve().parents[2]
_SCHEMA_PATH = APP_ROOT / "config.schema.json"
_MOUNTED = Path("/mnt/voyager/config.yaml")
_DEFAULT = APP_ROOT / "config.yaml"

#: Fallback basic-auth credentials, used only when config omits basic_auth.keys.
_DEFAULT_AUTH_KEYS = (
    "YWRtaW46c2VjcmV0MTIz",  # admin:secret123
    "YWRtaW46YWRtaW4=",      # admin:admin
)

#: The seeded user the container acts as when config says nothing.
_DEFAULT_USER_ID = "1"

#: Static, image-baked description of every MCP surface, keyed by surface name.
#: Read from mcp/surfaces.json so mcp/server.py, this module and the container
#: renderer all agree without importing each other. Only `enabled` and `port` are
#: runtime-configurable (apps.<app>.mcp_servers.<name>); route/upstream/program
#: are fixed by the image.
_SURFACES_PATH = APP_ROOT / "mcp" / "surfaces.json"

#: Ports owned by other processes in the container. A surface configured onto one
#: of these could never bind, so the config is refused rather than half-applied.
_RESERVED_PORTS = {80: "nginx", 8000: "backend", 3000: "frontend"}


@lru_cache
def known_surfaces() -> dict[str, dict[str, Any]]:
    """mcp/surfaces.json, keyed by surface name. Empty when the file is absent."""
    if not _SURFACES_PATH.exists():
        return {}
    data = json.loads(_SURFACES_PATH.read_text())
    return {s["name"]: s for s in data.get("surfaces", [])}


def config_path() -> Path | None:
    override = os.getenv("RUNTIME_CONFIG_PATH")
    for candidate in (Path(override) if override else None, _MOUNTED, _DEFAULT):
        if candidate and candidate.exists():
            return candidate
    return None


@lru_cache
def load_config() -> dict[str, Any]:
    """Read + validate the mounted config exactly once (fail fast on a bad config)."""
    path = config_path()
    if path is None:
        return {}

    import yaml  # local import: only needed at startup

    cfg = yaml.safe_load(path.read_text()) or {}

    if _SCHEMA_PATH.exists():
        from jsonschema import Draft202012Validator, FormatChecker

        schema = json.loads(_SCHEMA_PATH.read_text())
        errors = sorted(
            Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(cfg),
            key=lambda e: list(e.path),
        )
        if errors:
            joined = "\n".join(f"  - {list(e.path)}: {e.message}" for e in errors)
            raise RuntimeError(f"{path} does not conform to config.schema.json:\n{joined}")
    _check_mcp_servers(cfg, path)
    return cfg


def _check_mcp_servers(cfg: dict[str, Any], path: Path | None) -> None:
    """Reject MCP entries the JSON schema cannot express: surface names this image
    does not ship, and ports that collide with each other or with another process.

    An unknown name used to be ignored in silence — a typo like `tool:` left the
    real surface running enabled on its default while the config claimed otherwise.
    """
    known = known_surfaces()
    if not known:
        return
    apps = cfg.get("apps")
    entries = list(apps.values()) if isinstance(apps, dict) else [cfg]
    problems: list[str] = []
    for app in entries:
        servers = (app or {}).get("mcp_servers") or {}
        if not isinstance(servers, dict):
            continue
        for name in servers:
            if name not in known:
                problems.append(
                    f"mcp_servers.{name}: unknown MCP surface "
                    f"(this image ships: {', '.join(sorted(known))})"
                )
        seen: dict[int, str] = {}
        for name, surface in known.items():
            raw = servers.get(name)
            entry: dict[str, Any] = raw if isinstance(raw, dict) else {}
            if entry.get("enabled") is False:
                continue
            port = int(entry.get("port", surface["port"]))
            if port in _RESERVED_PORTS:
                problems.append(f"mcp_servers.{name}.port: {port} is used by {_RESERVED_PORTS[port]}")
            if port in seen:
                problems.append(f"mcp_servers.{name}.port: {port} is also used by mcp_servers.{seen[port]}")
            seen.setdefault(port, name)
    if problems:
        joined = "\n".join(f"  - {p}" for p in problems)
        raise RuntimeError(f"{path} has invalid mcp_servers:\n{joined}")


def _safe_config() -> dict[str, Any]:
    """Like load_config() but never raises — for consumers that must degrade
    gracefully rather than crash (link building, port lookup in start.sh)."""
    try:
        return load_config()
    except Exception:
        return {}


# ── app resolution ──────────────────────────────────────────────────────────
# Per-app settings live under apps.<name>. For single-app runtimes the sole app
# is auto-resolved when no app_key is given.

#: The app these consumers mean when they do not name one. A single-app runtime
#: resolves its sole app automatically; this names it for the multi-app case.
APP_KEY = os.getenv("RUNTIME_APP_KEY") or "quickbooks"


def _resolve_app(cfg: dict[str, Any], app_key: str | None) -> dict[str, Any]:
    apps = cfg.get("apps")
    if isinstance(apps, dict) and apps:
        if app_key is None:
            # One app: it is unambiguous. Several: fall back to this process's
            # declared app rather than guessing.
            app_key = next(iter(apps)) if len(apps) == 1 else APP_KEY
        entry = apps.get(app_key)
        if not isinstance(entry, dict):
            # Returning {} here silently handed every caller a built-in default
            # while a perfectly good config sat unread — the configured user,
            # seed, MCP port and public URL all quietly ignored. Say so instead.
            raise RuntimeError(
                f"config.yaml has no apps.{app_key!r} (present: {sorted(apps)}). "
                "Set RUNTIME_APP_KEY to the app this process serves, or add that "
                "entry to the config."
            )
        return entry
    return cfg  # legacy flat config: top level is the single app


# ── global accessors (runtime-wide) ─────────────────────────────────────────

def cfg_project_name(default: str = "Rl_Quickbooks") -> str:
    return load_config().get("project_name") or default


def cfg_control_hub_url(default: str = "") -> str:
    """control_hub_url — the runtime-control hub this app announces itself to.

    Global, not per-app: one running image registers once. Empty disables registration.
    """
    value = _safe_config().get("control_hub_url")
    return str(value) if value else default


def cfg_basic_auth_enabled(default: bool = True) -> bool:
    """basic_auth.enabled. Defaults to True — with no config to read, the gate
    stays ON. Absent configuration must not silently unprotect the endpoints;
    turning auth off has to be something a config says explicitly.
    """
    ba = load_config().get("basic_auth")
    if not isinstance(ba, dict) or "enabled" not in ba:
        return default
    return bool(ba["enabled"])


def cfg_auth_keys() -> set[str]:
    """basic_auth.keys.

    The built-in fallback applies ONLY while the gate is off, where the keys are
    inert. With `enabled: true` and no keys, falling back would have accepted the
    credentials shipped in this repo — publicly known, and the same in every
    environment — so that combination is refused instead.
    """
    cfg = load_config()
    ba = cfg.get("basic_auth") or {}
    keys = ba.get("keys")
    if isinstance(keys, list) and keys:
        return set(keys)
    # Only refuse when a config EXPLICITLY switches the gate on and omits keys.
    # With no config at all there is nothing to contradict, and raising here
    # turned a missing file into a container that will not boot rather than one
    # running on its built-in defaults.
    if cfg and cfg_basic_auth_enabled():
        raise RuntimeError(
            "basic_auth.enabled is true but basic_auth.keys is empty. Refusing to "
            "fall back to the credentials shipped in this repository — set "
            "basic_auth.keys to deployment-provided base64(user:password) values."
        )
    return set(_DEFAULT_AUTH_KEYS)


# ── per-app accessors ───────────────────────────────────────────────────────

def _login(app_key: str | None = None) -> dict[str, Any]:
    return _resolve_app(load_config(), app_key).get("login") or {}


def cfg_current_user_id(default: str = _DEFAULT_USER_ID, app_key: str | None = None) -> str:
    """apps.<app>.login.user_id — the acting user id, as a string."""
    user_id = _login(app_key).get("user_id")
    return str(user_id) if user_id else default


def cfg_app_url(default: str = "", app_key: str | None = None) -> str:
    """apps.<app>.app_url — this deployment's public origin.

    Empty is meaningful and is the delivered default: with no configured origin
    the tools use the address each request actually arrived on, which is correct
    on any host. Set it only where a proxy rewrites Host.
    """
    app = _resolve_app(_safe_config(), app_key)
    return app.get("app_url") or default


def cfg_reference_timestamp(default: str = "", app_key: str | None = None) -> str:
    """apps.<app>.reference_current_timestamp — '' means real system time."""
    app = _resolve_app(_safe_config(), app_key)
    return app.get("reference_current_timestamp") or default


def cfg_database_seed(default: str = "", app_key: str | None = None) -> str:
    """apps.<app>.database_seed — path to a seed SQLite DB, or '' for the baked DB."""
    app = _resolve_app(_safe_config(), app_key)
    return app.get("database_seed") or default


def _mcp_entry(server: str, app_key: str | None) -> dict[str, Any]:
    entry = (_resolve_app(_safe_config(), app_key).get("mcp_servers") or {}).get(server)
    return entry if isinstance(entry, dict) else {}


def mcp_enabled(server: str, default: bool = True, app_key: str | None = None) -> bool:
    """apps.<app>.mcp_servers.<server>.enabled — per SURFACE, not per server process.

    False means that one route is not started, its nginx location answers 503, and
    /health reports it "disabled". A surface the config omits stays enabled.
    """
    entry = _mcp_entry(server, app_key)
    if "enabled" not in entry:
        return default
    return bool(entry["enabled"])


def mcp_port(server: str, default: int | None = None, app_key: str | None = None) -> int:
    """Port the named MCP surface binds; nginx's upstream is retargeted to it."""
    port = _mcp_entry(server, app_key).get("port")
    if isinstance(port, int):
        return port
    if default is not None:
        return default
    surface = known_surfaces().get(server)
    if surface is None:
        raise KeyError(f"unknown MCP surface {server!r}")
    return int(surface["port"])


def mcp_servers(app_key: str | None = None) -> dict[str, dict[str, Any]]:
    """Every surface this image ships, resolved against config.yaml.

    `{name: {enabled, port, route, upstream, program, port_env, pkg}}`. Surfaces
    the config omits appear enabled on their built-in port. This is the one list
    the container renderer and the health check both walk, so "what config says"
    and "what is running" can never be derived from different sources.
    """
    return {
        name: {
            **surface,
            "enabled": mcp_enabled(name, True, app_key),
            "port": mcp_port(name, None, app_key),
        }
        for name, surface in known_surfaces().items()
    }
