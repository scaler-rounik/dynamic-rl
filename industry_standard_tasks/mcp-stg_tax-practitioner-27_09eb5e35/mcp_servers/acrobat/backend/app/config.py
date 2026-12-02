"""Application settings for the backend.

Runtime behavior is sourced from the mounted `config.yaml` via the single reader
`app/runtime_config.py` (validated against `config.schema.json`). Env-var aliases
below remain as internal overrides for tooling/tests — `config.yaml` is the
external interface. Build/deploy metadata (AWS account, ECR repo, version) lives
in `app.config`, read by the shell scripts, not here.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings

from app.runtime_config import (
    cfg_auth_keys,
    cfg_basic_auth_enabled,
    cfg_current_user_id,
    cfg_environment,
    cfg_project_name,
    cfg_reference_timestamp,
)

APP_ROOT = Path(__file__).resolve().parents[2]


# Defaults come from the mounted config.yaml (config.schema.json is the
# contract). See app/runtime_config.py.
def _default_project_name() -> str:
    return cfg_project_name()


def _default_current_date() -> str:
    """Frozen 'now' from config.yaml (apps.<app>.reference_current_timestamp).

    Empty string means use real system time.
    """
    return cfg_reference_timestamp()


def _default_auth_enabled() -> bool:
    """config.yaml `basic_auth.enabled`. Fails safe: a broken config leaves auth on."""
    return cfg_basic_auth_enabled()


def _default_auth_keys() -> set[str]:
    """config.yaml `basic_auth.keys`, else the built-in defaults."""
    return cfg_auth_keys()


def _default_environment() -> str:
    """config.yaml `environment` — the deployment label reported by /api/health."""
    return cfg_environment()


def _default_current_user_id() -> str:
    """config.yaml `apps.<app>.login.user_id` — the user the session acts as."""
    return cfg_current_user_id()


class Settings(BaseSettings):
    """Runtime configuration loaded from config.yaml (with env-var overrides)."""

    project_name: str = Field(default_factory=_default_project_name, description="Base app title.")
    api_prefix: str = Field(default="/api", description="Shared API prefix.")
    environment: str = Field(
        default_factory=_default_environment,
        validation_alias=AliasChoices("ENVIRONMENT", "RL_ENV_ENVIRONMENT"),
        description="Deployment environment name reported by /api/health (config.yaml `environment`).",
        examples=["development", "production"],
    )
    database_path: Path = Field(
        default_factory=lambda: APP_ROOT / "backend" / "data" / "data.db",
        description="Absolute path to the SQLite database file.",
    )
    runtime_upload_dir: Path = Field(
        default_factory=lambda: APP_ROOT / "backend" / "data" / "uploads",
        description=(
            "Absolute path where runtime-uploaded file blobs are stored. "
            "Overridden via RL_ENV_RUNTIME_UPLOAD_DIR in the standalone DMG "
            "launcher so writes land in ~/Library/Application Support/<bundle>/data/uploads "
            "instead of the read-only .app bundle."
        ),
    )
    allow_origins: list[str] = Field(default_factory=lambda: ["*"], description="CORS origins.")

    # Basic Auth configuration for protected endpoints.
    # Priority: ENV var > config.yaml (basic_auth) > default (True).
    basic_auth_enabled: bool = Field(
        default_factory=_default_auth_enabled,
        validation_alias=AliasChoices("BASIC_AUTH_ENABLED", "RL_ENV_BASIC_AUTH_ENABLED"),
        description="Enable basic authentication for protected endpoints. Set in config.yaml (basic_auth.enabled).",
    )
    auth_key: str = Field(
        default="",
        validation_alias=AliasChoices("AUTH_KEY", "RL_ENV_AUTH_KEY"),
        description="Base64 encoded username:password to bypass basic auth prompt.",
    )
    auth_keys: set[str] = Field(
        default_factory=_default_auth_keys,
        description="Valid base64-encoded credentials loaded from config.yaml (basic_auth.keys).",
    )

    # Date override: when set, datetime.utcnow() returns this frozen date (via
    # datetime_override at startup).
    # Priority: RL_ENV_CURRENT_DATE env var > config.yaml
    # (apps.<app>.reference_current_timestamp) > real system time.
    current_date: str = Field(
        default_factory=_default_current_date,
        validation_alias=AliasChoices("CURRENT_DATE", "RL_ENV_CURRENT_DATE"),
        description="ISO date to freeze time to. Empty string = real system time.",
    )

    # Single-user app: id of the logged-in user row in the `users` table, from
    # config.yaml apps.<app>.login.user_id. The profile (name, email) lives in
    # the DB and is seeded on first run. Read via app/services/current_user.py.
    current_user_id: str = Field(
        default_factory=_default_current_user_id,
        validation_alias=AliasChoices("CURRENT_USER_ID", "RL_ENV_CURRENT_USER_ID"),
        description="Id of the user to treat as logged-in, from config.yaml login.user_id.",
        examples=["user_default"],
    )

    class Config:
        env_prefix = "RL_ENV_"
        case_sensitive = False
        populate_by_name = True  # Allow both alias and field name


@lru_cache
def get_settings() -> Settings:
    """Return memoized settings instance."""

    settings = Settings()
    database_dir = settings.database_path.parent
    database_dir.mkdir(parents=True, exist_ok=True)
    if not settings.database_path.exists():
        settings.database_path.touch()
    # Ensure the runtime upload dir exists. In the dev tree this is the
    # gitignored backend/data/uploads/; in the standalone DMG it's the
    # writable per-user Application Support path injected via env var.
    settings.runtime_upload_dir.mkdir(parents=True, exist_ok=True)
    return settings


settings = get_settings()
