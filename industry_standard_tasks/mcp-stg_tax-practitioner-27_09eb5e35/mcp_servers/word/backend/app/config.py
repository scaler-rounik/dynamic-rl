"""Application settings.

Runtime behaviour is sourced exclusively from the mounted `config.yaml`, through the
single reader `app/runtime_config.py` (validated against `config.schema.json`).

Those values are exposed as read-only PROPERTIES on purpose: `BaseSettings` applies
`env_prefix` to every declared field, so a field named `project_name` would still be
overridable with `RL_ENV_PROJECT_NAME` — and `default_user_id` used to be settable
with `NEXT_PUBLIC_USER_ID`. Properties are not fields, so nothing — not an env var,
not `app.config` — can override what config.yaml says.

The only remaining env-readable fields are infrastructure rather than behaviour:
where the SQLite file lives (`RL_ENV_DATABASE_PATH`, which `docker/start.sh` must
share to place the seed), the API route prefix, and the CORS list.

Build/deploy metadata (ECR repo, image version, AWS account) stays in `app.config`,
read by the shell scripts, never here.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings

from app.runtime_config import (
    cfg_app_url,
    cfg_auth_bypass_key,
    cfg_auth_keys,
    cfg_basic_auth_enabled,
    cfg_current_user_id,
    cfg_environment,
    cfg_project_name,
    cfg_reference_timestamp,
)

APP_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Infrastructure fields (env-readable) plus runtime behaviour (config.yaml only)."""

    # ── Infrastructure: where things live, not how the app behaves ──────────
    api_prefix: str = Field(default="/api", description="Shared API prefix.")
    database_path: Path = Field(
        default_factory=lambda: APP_ROOT / "backend" / "data" / "data.db",
        description="Absolute path to the SQLite database file.",
    )
    allow_origins: list[str] = Field(default_factory=lambda: ["*"], description="CORS origins.")

    # ── Runtime behaviour: config.yaml is the only source ──────────────────
    @property
    def project_name(self) -> str:
        """Human-readable runtime name (project_name)."""
        return cfg_project_name()

    @property
    def environment(self) -> str:
        """Deployment label reported on /api/health (environment)."""
        return cfg_environment()

    @property
    def basic_auth_enabled(self) -> bool:
        """Whether Basic Auth is enforced on protected routes (basic_auth.enabled)."""
        return cfg_basic_auth_enabled()

    @property
    def auth_key(self) -> str:
        """Credential accepted without a prompt (basic_auth.bypass_key); '' = none."""
        return cfg_auth_bypass_key()

    @property
    def valid_auth_keys(self) -> set[str]:
        """Accepted credentials (basic_auth.keys)."""
        return cfg_auth_keys()

    @property
    def current_date(self) -> str:
        """Frozen 'now' (apps.<app>.reference_current_timestamp); '' = real system time.

        Applied by app/datetime_override.py at startup, before the route modules
        import datetime.
        """
        return cfg_reference_timestamp()

    @property
    def app_url(self) -> str:
        """Public base URL of this app (apps.<app>.app_url).

        Used to build absolute links that leave the app — e.g. comment share URLs.
        """
        return cfg_app_url()

    @property
    def default_user_id(self) -> int:
        """Acting user id (users.id), from apps.<app>.login.user_id.

        Returned to the frontend by /api/health and used by the MCP surface as
        owner_id, so all three act as the same user.
        """
        return cfg_current_user_id()

    class Config:
        env_prefix = "RL_ENV_"
        case_sensitive = False
        env_file = APP_ROOT / "backend" / ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"
        populate_by_name = True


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
