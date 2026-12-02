"""Runtime configuration loader — the single reader for config.yaml.

config.yaml is the ONE external configuration interface for this image: read once
at startup, validated against config.schema.json, applied to the app. Every
runtime-configurable value comes from here. Nothing else may source runtime
behaviour — not app.config, not os.getenv, not a post-startup API call. Changing
behaviour means changing a value in config.yaml.

Resolution order (first that exists wins):
  1. $RUNTIME_CONFIG_PATH       explicit override (tests / local docker)
  2. /mnt/voyager/config.yaml   what the orchestrator mounts at runtime
  3. <repo>/config.yaml         the delivered default (dev, build.sh, baked image)

The config is REQUIRED. Missing, unparseable, or schema-invalid all raise
ConfigError so startup fails fast rather than running on invented defaults — the
whole point of the contract is that behaviour is never implicit.

The single sanctioned env var is RL_ENV_DATABASE_SEED, which the contract itself
documents as overriding apps.<app>.database_seed; docker/start.sh applies it.

Build/deploy metadata (ECR repo, image version, AWS account) stays in app.config,
read by the shell scripts, never here.

Run as a script (`python app/runtime_config.py`) to validate the config and emit
the shell assignments docker/start.sh consumes, in a single interpreter start.
"""

from __future__ import annotations

import copy
import json
import os
import shlex
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

APP_ROOT = Path(__file__).resolve().parents[2]
_SCHEMA_PATH = APP_ROOT / "config.schema.json"
_MOUNTED = Path("/mnt/voyager/config.yaml")
_DEFAULT = APP_ROOT / "config.yaml"


class ConfigError(RuntimeError):
    """config.yaml is missing or does not satisfy the contract. Always fatal."""


def config_path() -> Path:
    override = os.getenv("RUNTIME_CONFIG_PATH")
    if override:
        # An explicit override that does not exist is a misconfigured launch, not a
        # reason to quietly fall back to the image-baked config.
        path = Path(override)
        if not path.exists():
            raise ConfigError(f"RUNTIME_CONFIG_PATH={override!r} does not exist")
        return path
    for candidate in (_MOUNTED, _DEFAULT):
        if candidate.exists():
            return candidate
    raise ConfigError(
        f"no config.yaml found at {_MOUNTED} or {_DEFAULT}; every RL env must ship one"
    )


@lru_cache
def _config() -> dict[str, Any]:
    """Read + validate the config exactly once. Raises on anything unusable.

    Private: the object returned here IS the cache. Handing it to a caller would
    let a stray mutation rewrite configuration for the whole process, so every
    public accessor either reads a scalar out of it or returns a deep copy.
    """
    path = config_path()

    import yaml  # local import: only needed at startup

    try:
        raw = yaml.safe_load(path.read_text())
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path} is not valid YAML: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"{path} must contain a mapping at the top level")

    if not _SCHEMA_PATH.exists():
        raise ConfigError(f"{_SCHEMA_PATH} is missing; the contract must ship with the config")

    from jsonschema import Draft202012Validator, FormatChecker

    schema = json.loads(_SCHEMA_PATH.read_text())
    errors = sorted(
        Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(raw),
        key=lambda e: list(e.path),
    )
    if errors:
        joined = "\n".join(f"  - {list(e.path) or ['<root>']}: {e.message}" for e in errors)
        raise ConfigError(f"{path} does not conform to config.schema.json:\n{joined}")
    return raw


def load_config() -> dict[str, Any]:
    """The validated config as a deep copy, so callers cannot mutate the cache."""
    return copy.deepcopy(_config())


# ── app resolution ──────────────────────────────────────────────────────────
# A single-app config resolves automatically. A multi-app config MUST name which
# app this process serves via RL_APP_KEY (or the APP_SLUG the orchestrator sets);
# an unresolvable selection raises rather than silently acting as another app.


@lru_cache
def resolved_app_key() -> str:
    apps = _config()["apps"]
    explicit = os.getenv("RL_APP_KEY") or os.getenv("APP_SLUG") or ""
    if explicit:
        if explicit not in apps:
            raise ConfigError(
                f"app {explicit!r} (RL_APP_KEY/APP_SLUG) is not declared in config.yaml; "
                f"known apps: {sorted(apps)}"
            )
        return explicit
    if len(apps) == 1:
        return str(next(iter(apps)))
    raise ConfigError(
        f"config.yaml declares {len(apps)} apps ({sorted(apps)}) but none was selected; "
        "set RL_APP_KEY to the app this process serves"
    )


def _app() -> dict[str, Any]:
    app: dict[str, Any] = _config()["apps"][resolved_app_key()]
    return app


def _login() -> dict[str, Any]:
    login: dict[str, Any] = _app()["login"]
    return login


# ── global accessors ────────────────────────────────────────────────────────


def cfg_project_name() -> str:
    return str(_config()["project_name"])


def cfg_control_hub_url() -> str:
    return str(_config()["control_hub_url"] or "")


def cfg_environment() -> str:
    """Deployment label the app reports (e.g. on /api/health)."""
    return str(_config()["environment"])


def cfg_basic_auth_enabled() -> bool:
    return bool(_config()["basic_auth"]["enabled"])


def cfg_auth_keys() -> set[str]:
    """Accepted credentials. The schema requires a non-empty list, so there is no
    built-in fallback set to drift away from what the config says."""
    return {str(k) for k in _config()["basic_auth"]["keys"]}


def cfg_auth_bypass_key() -> str:
    return str(_config()["basic_auth"]["bypass_key"])


# ── per-app accessors ───────────────────────────────────────────────────────

def cfg_current_user_id() -> int:
    """apps.<app>.login.user_id"""
    return int(_login()["user_id"])


def cfg_app_url() -> str:
    return str(_app()["app_url"])


def cfg_reference_timestamp() -> str:
    return str(_app()["reference_current_timestamp"] or "")


def cfg_database_seed() -> str:
    """apps.<app>.database_seed — RL_ENV_DATABASE_SEED overrides this (start.sh)."""
    return str(_app()["database_seed"] or "")


def cfg_mcp_servers() -> dict[str, dict[str, Any]]:
    """apps.<app>.mcp_servers — declared name -> {enabled, port}, as a deep copy."""
    servers: dict[str, dict[str, Any]] = copy.deepcopy(_app()["mcp_servers"])
    return servers


def _mcp_name(name: str | None = None) -> str:
    """Resolve which declared surface is meant, by name rather than by identity."""
    servers = _app()["mcp_servers"]
    if name is None:
        if len(servers) != 1:
            raise ConfigError(
                f"{len(servers)} MCP surfaces declared ({sorted(servers)}); name the one you mean"
            )
        return str(next(iter(servers)))
    if name not in servers:
        raise ConfigError(f"MCP surface {name!r} is not declared; known: {sorted(servers)}")
    return name


def _mcp_surface(name: str | None = None) -> dict[str, Any]:
    """The selected surface, read straight from the validated cache."""
    surface: dict[str, Any] = _app()["mcp_servers"][_mcp_name(name)]
    return surface


def cfg_mcp_enabled(name: str | None = None) -> bool:
    return bool(_mcp_surface(name)["enabled"])


def cfg_mcp_port(name: str | None = None) -> int:
    return int(_mcp_surface(name)["port"])


# ── shell bridge ────────────────────────────────────────────────────────────


def shell_exports() -> str:
    """One interpreter start for docker/start.sh: validate, then emit every value
    it needs as `eval`-safe assignments."""
    # _mcp_name raises when several surfaces are declared and none is named,
    # rather than silently exporting whichever happens to come first.
    name = _mcp_name()
    surface = _mcp_surface(name)
    values: dict[str, Any] = {
        "CFG_APP_SLUG": resolved_app_key(),
        "CFG_APP_URL": cfg_app_url(),
        "CFG_REFERENCE_TIMESTAMP": cfg_reference_timestamp(),
        "CFG_DATABASE_SEED": cfg_database_seed(),
        "CFG_CONTROL_HUB_URL": cfg_control_hub_url(),
        "CFG_MCP_NAME": name,
        "CFG_MCP_ENABLED": "1" if surface["enabled"] else "0",
        "CFG_MCP_PORT": str(surface["port"]),
    }
    return "\n".join(f"{k}={shlex.quote(str(v))}" for k, v in values.items())


if __name__ == "__main__":
    try:
        print(shell_exports())
    except ConfigError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc
