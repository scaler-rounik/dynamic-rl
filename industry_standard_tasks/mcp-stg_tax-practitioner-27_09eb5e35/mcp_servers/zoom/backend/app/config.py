"""Application settings for the backend.

Runtime *behaviour* comes from config.yaml, read and schema-validated once by
`app.runtime_config`. app.config keeps build/deploy metadata only (AWS account,
ECR repository, version) — read by the shell scripts, not here. The RL_ENV_*
aliases remain as internal overrides for tooling and tests; config.yaml is the
external interface.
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
    cfg_database_seed,
    cfg_project_name,
    cfg_reference_timestamp,
)

APP_ROOT = Path(__file__).resolve().parents[2]
APP_CONFIG_PATH = APP_ROOT / "app.config"


def _default_project_name() -> str:
    return cfg_project_name("Rl_")


def _default_current_date() -> str:
    """apps.<app>.reference_current_timestamp; "" = real system time."""
    return cfg_reference_timestamp("")


def _default_auth_enabled() -> bool:
    """basic_auth.enabled from config.yaml (ON when there is no config to read)."""
    return cfg_basic_auth_enabled()


def _default_auth_keys() -> set[str]:
    """basic_auth.keys from config.yaml."""
    return cfg_auth_keys()


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables."""

    project_name: str = Field(default_factory=_default_project_name, description="Base app title.")
    api_prefix: str = Field(default="/api", description="Shared API prefix.")
    database_path: Path = Field(
        default_factory=lambda: APP_ROOT / "backend" / "data" / "data.db",
        description="Absolute path to the SQLite database file.",
    )
    allow_origins: list[str] = Field(default_factory=lambda: ["*"], description="CORS origins.")

    # Basic Auth configuration for protected endpoints
    # Priority: ENV var > app.config > default (True)
    basic_auth_enabled: bool = Field(
        default_factory=_default_auth_enabled,
        validation_alias=AliasChoices("BASIC_AUTH_ENABLED", "RL_ENV_BASIC_AUTH_ENABLED"),
        description="Enable basic authentication for protected endpoints. Set in app.config or via env var.",
    )
    auth_key: str = Field(
        default="",
        validation_alias=AliasChoices("AUTH_KEY", "RL_ENV_AUTH_KEY"),
        description="Base64 encoded username:password to bypass basic auth prompt.",
    )
    auth_keys: set[str] = Field(
        default_factory=_default_auth_keys,
        description="Valid base64-encoded credentials loaded from app.config.",
    )

    # Date override: when set, datetime.utcnow() returns this frozen date (via datetime_override at startup).
    # Priority: RL_ENV_CURRENT_DATE env var > app.config current_date > real system time.
    current_date: str = Field(
        default_factory=_default_current_date,
        validation_alias=AliasChoices("CURRENT_DATE", "RL_ENV_CURRENT_DATE"),
        description="ISO date to freeze time to. Empty string = real system time.",
    )

    # Hard-coded current user id used by endpoints that act on behalf of "the
    # logged-in user" until real auth is wired up. Matches the seeded user.
    current_user_id: int = Field(
        default_factory=lambda: int(cfg_current_user_id("1")),
        description="users.id this container acts as — apps.<app>.login.user_id.",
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
    return settings


settings = get_settings()
