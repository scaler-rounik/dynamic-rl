"""Runtime configuration loader — the single reader for config.yaml.

The mounted config.yaml is the one external configuration interface: read once at
startup, validated against config.schema.json, applied to the app. This module is
the ONLY place that parses config.yaml; the backend and docker/start.sh both use it.

Resolution order (first that exists wins):
  1. $RUNTIME_CONFIG_PATH       explicit override (tests / local docker)
  2. /mnt/voyager/config.yaml   what the orchestrator mounts at runtime
  3. <repo>/config.yaml         the delivered default (dev, build.sh, baked image)

Missing file -> {} (built-in defaults, so the app still boots). Present but
invalid -> load_config() raises (fail fast).

Runtime *behavior* lives here (config.yaml); build/deploy metadata (AWS account,
ECR repo, image version) stays in app.config, read by the shell scripts.

Imports nothing from the `app` package on purpose: start.sh runs this file
directly (`python app/runtime_config.py <key>`) so a config error is reported as a
config error, not as a failure to import the FastAPI app.
"""

from __future__ import annotations

import json
import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

APP_ROOT = Path(__file__).resolve().parents[2]
_SCHEMA_PATH = APP_ROOT / "config.schema.json"
_MOUNTED = Path("/mnt/voyager/config.yaml")
_DEFAULT = APP_ROOT / "config.yaml"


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
    return cfg


def _safe_config() -> dict[str, Any]:
    """Like load_config() but never raises — for consumers that must degrade
    gracefully rather than crash."""
    try:
        return load_config()
    except Exception:
        return {}


# ── app resolution ──────────────────────────────────────────────────────────
# Per-app settings live under apps.<name>. For single-app runtimes the sole app
# is auto-resolved when no app_key is given.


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


def cfg_app_slug(default: str = "whatsapp") -> str:
    """Name of the sole app under `apps` — the slug this env registers with the hub."""
    apps = _safe_config().get("apps")
    if isinstance(apps, dict) and apps:
        return str(next(iter(apps)))
    return default


# ── global accessors (runtime-wide) ─────────────────────────────────────────


def cfg_project_name(default: str = "Rl_Whatsapp") -> str:
    return str(load_config().get("project_name") or default)


def cfg_control_hub_url(default: str = "") -> str:
    return str(_safe_config().get("control_hub_url") or default)


def cfg_basic_auth_enabled(default: bool = True) -> bool:
    ba = load_config().get("basic_auth")
    if not isinstance(ba, dict) or "enabled" not in ba:
        return default
    return bool(ba["enabled"])


def cfg_auth_keys() -> set[str]:
    """Accepted credentials from config.yaml (basic_auth.keys).

    No built-in fallback — credentials must come from config. An empty set means
    nothing authenticates, so enabling basic_auth requires configuring keys.
    """
    ba = load_config().get("basic_auth") or {}
    keys = ba.get("keys")
    return set(keys) if isinstance(keys, list) and keys else set()


# ── per-app accessors ───────────────────────────────────────────────────────


def _login(app_key: str | None = None) -> dict[str, Any]:
    return _resolve_app(load_config(), app_key).get("login") or {}


def cfg_current_user_id(default: str = "u_owner", app_key: str | None = None) -> str:
    return str(_login(app_key).get("user_id") or default)


def cfg_app_url(default: str = "http://localhost", app_key: str | None = None) -> str:
    app = _resolve_app(_safe_config(), app_key)
    return str(app.get("app_url") or default)


def cfg_reference_timestamp(default: str = "", app_key: str | None = None) -> str:
    app = _resolve_app(_safe_config(), app_key)
    return str(app.get("reference_current_timestamp") or default)


def cfg_database_seed(default: str = "", app_key: str | None = None) -> str:
    """apps.<app>.database_seed — path to a seed SQLite DB, or '' for the baked DB."""
    app = _resolve_app(_safe_config(), app_key)
    return str(app.get("database_seed") or default)


# ── CLI: used by docker/start.sh ────────────────────────────────────────────
# Invoked as `python /app/backend/app/runtime_config.py <key>` — running the file
# directly keeps the `app` package (and the whole FastAPI import graph) out of the
# startup preflight, so `validate` reports config errors and nothing else.

_CLI: dict[str, Any] = {
    "validate": lambda: "",
    "reference_timestamp": cfg_reference_timestamp,
    "database_seed": cfg_database_seed,
    "control_hub_url": cfg_control_hub_url,
    "app_url": cfg_app_url,
    "app_slug": cfg_app_slug,
}


def _main(argv: list[str]) -> int:
    key = argv[1] if len(argv) > 1 else "validate"
    if key not in _CLI:
        print(f"unknown key '{key}'; expected one of {', '.join(_CLI)}", file=sys.stderr)
        return 2
    load_config()  # always validate first: a bad config must fail, not fall back
    print(_CLI[key]())
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
