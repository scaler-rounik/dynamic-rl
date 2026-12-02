"""Database engine and session configuration."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.config import settings

DATABASE_URL = f"sqlite+pysqlite:///{settings.database_path}"
BACKEND_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI_PATH = BACKEND_ROOT / "alembic.ini"
ALEMBIC_SCRIPT_PATH = BACKEND_ROOT / "alembic"

engine = create_engine(
    DATABASE_URL,
    echo=False,
    future=True,
    connect_args={"check_same_thread": False},
)


# Enable foreign key enforcement for SQLite (disabled by default)
@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
    """Per-connection pragmas.

    `busy_timeout` defaulted to 0, so a statement that met a held write lock raised
    "database is locked" at once with no retry. This database is in `delete`
    (rollback-journal) mode, where a writer excludes readers for the whole file, and
    opening a workbook writes `last_accessed_at` on every load -- so an ordinary
    viewport read raced that write and the sheet hung on its loading spinner. A short
    wait is what keeps ordinary concurrent access from surfacing as a spurious 500.
    Measured here at 1,657,378 cells over a 593 MB file. `rl_epic` carries the same
    fix and the same reasoning in its own `session.py`.
    """
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    # WAL, the half a timeout cannot substitute for: in the default `delete`
    # (rollback) journal a writer excludes readers across the whole file, and
    # SQLite returns SQLITE_BUSY at COMMIT -- without consulting the busy
    # handler -- when a transaction that began as a reader upgrades while
    # another reader holds a shared lock. Set here rather than left to the
    # file header so a restored or rebuilt database gets it too.
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    """
    Ensure the database schema is up to date.

    Normal application startup should apply any pending Alembic migrations so
    local databases don't drift behind newly added models/routes.
    """
    if os.environ.get("ALEMBIC_RUNNING") or os.environ.get("SEEDING"):
        return

    alembic_cfg = Config(str(ALEMBIC_INI_PATH))
    alembic_cfg.set_main_option("script_location", str(ALEMBIC_SCRIPT_PATH))
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite:///{settings.database_path}")
    command.upgrade(alembic_cfg, "head")
