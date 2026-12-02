"""Database engine and session configuration."""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.db.base import Base

logger = logging.getLogger(__name__)

DATABASE_URL = f"sqlite+pysqlite:///{settings.database_path}"

engine = create_engine(
    DATABASE_URL,
    echo=False,
    future=True,
    connect_args={"check_same_thread": False},
)

# SQLite pragmas, per connection.
#
# `busy_timeout` defaults to 0, so a statement that meets a held lock fails at once
# with "database is locked" instead of waiting. `journal_mode=WAL` is the half that
# actually matters: in the default `delete` (rollback) journal a writer excludes
# readers across the whole file, and SQLite returns SQLITE_BUSY at COMMIT -- without
# consulting the busy handler -- when a transaction that began as a reader upgrades
# while another reader holds a shared lock. No timeout value can clear that, which is
# why rl_ms_excel's workbook hung on its loading spinner until the database was moved
# to WAL. `rl_epic` and `rl_docusign` already carry the timeout; `rl_tallyprime`
# already sets WAL.
@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    """Run Alembic migrations to ensure database is up to date."""

    import os

    from app import models  # noqa: F401  # Import for side-effects (registers models)

    # Skip migrations if we're running Alembic commands (prevent recursion)
    if os.environ.get("ALEMBIC_RUNNING"):
        return

    # Get the path to alembic.ini
    backend_root = Path(__file__).resolve().parents[2]
    alembic_ini_path = backend_root / "alembic.ini"

    if not alembic_ini_path.exists():
        logger.warning(
            f"alembic.ini not found at {alembic_ini_path}. "
            "Falling back to create_all() - migrations are not configured."
        )
        Base.metadata.create_all(bind=engine)
        return

    # Create Alembic config and run migrations
    alembic_cfg = Config(str(alembic_ini_path))
    # alembic.ini's script_location is relative ("alembic"), which Alembic resolves
    # against the CWD — so init_db() breaks when invoked from a different working dir
    # (e.g. the start.sh config-validation preflight runs from /app, not /app/backend).
    # Pin it to an absolute path next to alembic.ini so migrations work from any CWD.
    alembic_cfg.set_main_option("script_location", str(backend_root / "alembic"))
    try:
        # Set environment variable to prevent recursion
        os.environ["ALEMBIC_RUNNING"] = "1"
        # Upgrade to the latest migration (head)
        command.upgrade(alembic_cfg, "head")
        logger.info("Database migrations applied successfully")
    except Exception as e:
        logger.error(f"Failed to run migrations: {e}")
        raise
    finally:
        # Clean up environment variable
        os.environ.pop("ALEMBIC_RUNNING", None)
