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
    cfg_app_url,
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


def _default_app_url() -> str:
    """apps.<app>.app_url — this deployment's public origin."""
    return cfg_app_url()


def _default_current_user_id() -> str:
    """apps.<app>.login.user_id — the acting session this runtime serves."""
    return cfg_current_user_id()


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
    upload_dir: Path = Field(
        default_factory=lambda: APP_ROOT / "backend" / "uploads",
        validation_alias=AliasChoices("UPLOAD_DIR", "RL_ENV_UPLOAD_DIR"),
        description="Root directory for user-uploaded files (attachments). Point at a persistent volume in prod.",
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

    # The acting user. Single source of truth for "who am I", read by both the API and
    # the MCP surface (mcp/tools/impl/core/config.py resolves it off this attribute) so
    # the two can never disagree. Sourced from apps.<app>.login.user_id in config.yaml.
    current_user_id: str = Field(
        default_factory=_default_current_user_id,
        validation_alias=AliasChoices("CURRENT_USER_ID", "RL_ENV_CURRENT_USER_ID"),
        description="Acting user id from apps.<app>.login.user_id.",
    )

    # Display name of the acting user. The schema has no users table, so this is how
    # a deployment names the signed-in person (greeting, avatar). "" = anonymous.
    current_user_name: str = Field(
        default="",
        validation_alias=AliasChoices("CURRENT_USER_NAME", "RL_ENV_CURRENT_USER_NAME"),
        description="Full name of the acting user, shown in the greeting and avatar.",
    )

    # Optional product areas. Off by default: Payroll renders as QBO's locked premium
    # upsell unless the deployment has employees on payroll and turns this on.
    payroll_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("PAYROLL_ENABLED", "RL_ENV_PAYROLL_ENABLED"),
        description="Unlock the Payroll area (sidebar, Home tab, Customize).",
    )

    # Public origin this deployment is reached at, so absolute links point back at
    # *this* app. Priority: APP_URL / RL_ENV_APP_URL env > config.yaml apps.<app>.app_url.
    # The MCP link builders read the APP_URL env var directly and fall back to the
    # origin each request arrived on, which stays correct behind a proxy.
    app_url: str = Field(
        default_factory=_default_app_url,
        validation_alias=AliasChoices("APP_URL", "RL_ENV_APP_URL"),
        description="Public base URL of the app; absolute URLs are built against it.",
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
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    return settings


settings = get_settings()
