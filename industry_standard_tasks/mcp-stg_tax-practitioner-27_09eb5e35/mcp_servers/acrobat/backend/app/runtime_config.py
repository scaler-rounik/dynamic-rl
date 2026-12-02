"""Runtime configuration loader — the single reader for config.yaml.

The mounted config.yaml is the one external configuration interface: read once at
startup, validated against config.schema.json, applied to the app. This module is
the ONLY place the backend parses config.yaml; app/config.py, main.py and
docker/start.sh all go through it.

Resolution order (first that exists wins):
  1. $RUNTIME_CONFIG_PATH       explicit override (tests / local docker)
  2. /mnt/voyager/config.yaml   what the orchestrator mounts at runtime
  3. <repo>/config.yaml         the delivered default (dev, build.sh, baked image)

Missing file -> {} (built-in defaults, so the app still boots). Present but
invalid -> load_config() raises (fail fast). Accessors go through _safe_config()
so a bad config degrades to defaults chosen to fail safe (auth stays enabled)
rather than crashing mid-request.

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

# Fallback basic-auth credentials used only when config omits basic_auth.keys.
_DEFAULT_AUTH_KEYS = (
    "YWRtaW46c2VjcmV0MTIz",
    "YWRtaW46YWRtaW4=",
)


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

    loaded = yaml.safe_load(path.read_text())
    cfg: dict[str, Any] = loaded if isinstance(loaded, dict) else {}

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
    return cfg


def _safe_config() -> dict[str, Any]:
    """Like load_config() but never raises — for consumers that must degrade
    gracefully rather than crash."""
    try:
        return load_config()
    except Exception:
        return {}


# ── app resolution ──────────────────────────────────────────────────────────
# Per-app settings live under apps.<name>. This runtime ships one app, so the
# sole entry is auto-resolved when no app_key is given.


def _resolve_app(cfg: dict[str, Any], app_key: str | None) -> dict[str, Any]:
    apps = cfg.get("apps")
    if isinstance(apps, dict) and apps:
        if app_key is None:
            app_key = next(iter(apps)) if len(apps) == 1 else None
        if app_key is None:
            return {}
        entry = apps.get(app_key)
        return entry if isinstance(entry, dict) else {}
    return cfg  # legacy flat config: top level is the single app


# ── global accessors (runtime-wide) ─────────────────────────────────────────


def cfg_project_name(default: str = "Rl_Adobe_Acrobat") -> str:
    return _safe_config().get("project_name") or default


def cfg_control_hub_url(default: str = "") -> str:
    return _safe_config().get("control_hub_url") or default


def cfg_environment(default: str = "development") -> str:
    return _safe_config().get("environment") or default


def cfg_basic_auth_enabled(default: bool = True) -> bool:
    """Fails safe: a config that can't be read leaves auth ENABLED."""
    ba = _safe_config().get("basic_auth")
    if not isinstance(ba, dict) or "enabled" not in ba:
        return default
    return bool(ba["enabled"])


def cfg_auth_keys() -> set[str]:
    ba = _safe_config().get("basic_auth") or {}
    keys = ba.get("keys") if isinstance(ba, dict) else None
    return set(keys) if isinstance(keys, list) and keys else set(_DEFAULT_AUTH_KEYS)


# ── per-app accessors ───────────────────────────────────────────────────────


def cfg_app(app_key: str | None = None) -> dict[str, Any]:
    """The resolved `apps.<app>` entry — `{}` when no single app can be resolved.

    The one app-resolution entry point, so every per-app accessor agrees about
    which app is current.
    """
    return _resolve_app(_safe_config(), app_key)


def _login(app_key: str | None = None) -> dict[str, Any]:
    return cfg_app(app_key).get("login") or {}


def cfg_current_user_id(default: str = "user_default", app_key: str | None = None) -> str:
    """apps.<app>.login.user_id — the seeded users.id the session acts as.

    This app keys `users` by a text id, so the value is used as-is (no int
    coercion); anything but a non-empty string falls back to the default.
    """
    value = _login(app_key).get("user_id")
    return value if isinstance(value, str) and value else default


def cfg_app_url(default: str = "http://localhost", app_key: str | None = None) -> str:
    return cfg_app(app_key).get("app_url") or default


def cfg_reference_timestamp(default: str = "", app_key: str | None = None) -> str:
    """apps.<app>.reference_current_timestamp — frozen 'now'; '' = real time."""
    return cfg_app(app_key).get("reference_current_timestamp") or default


def cfg_database_seed(default: str = "", app_key: str | None = None) -> str:
    """apps.<app>.database_seed — path to a seed SQLite DB, or '' for the baked DB."""
    return cfg_app(app_key).get("database_seed") or default
