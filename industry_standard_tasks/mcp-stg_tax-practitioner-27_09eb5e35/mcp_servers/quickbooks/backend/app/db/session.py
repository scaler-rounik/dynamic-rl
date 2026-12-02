"""Database engine and session configuration."""

import logging
import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.clock import now as clock_now
from app.config import settings
from app.db.base import Base

logger = logging.getLogger(__name__)

DATABASE_URL = f"sqlite+pysqlite:///{settings.database_path}"

_db_path = str(settings.database_path)
_last_inode: int | None = None


def _get_db_inode() -> int | None:
    """Get the inode of the DB file to detect replacement."""
    try:
        return os.stat(_db_path).st_ino
    except OSError:
        return None


_last_inode = _get_db_inode()

engine = create_engine(
    DATABASE_URL,
    echo=False,
    future=True,
    connect_args={"check_same_thread": False},
)

@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_conn, connection_record):  # type: ignore[no-untyped-def]
    cursor = dbapi_conn.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@event.listens_for(SessionLocal, "before_flush")
def _stamp_frozen_timestamps(session, flush_context, instances):  # type: ignore[no-untyped-def]
    """Make ``created_at``/``updated_at`` honour the configured frozen clock.

    35 models declare these columns as ``server_default=func.now()``, which
    SQLAlchemy compiles to SQLite ``CURRENT_TIMESTAMP``. SQLite evaluates that
    itself, so it bypasses ``app.datetime_override`` entirely and records real
    wall-clock time even when ``current_date`` is frozen — e.g. a record created
    with the clock pinned to 2026-03-12 was stored as 2026-07-28.

    Supplying the value from Python means the server default is not used. Doing
    it in one flush hook keeps the fix in a single place instead of editing
    every model.

    No-op when ``current_date`` is unset, so real deployments keep real time.
    """
    if not settings.current_date:
        return

    ts = clock_now()

    for obj in session.new:
        if hasattr(obj, "created_at") and getattr(obj, "created_at", None) is None:
            obj.created_at = ts
        if hasattr(obj, "updated_at") and getattr(obj, "updated_at", None) is None:
            obj.updated_at = ts

    for obj in session.dirty:
        if not session.is_modified(obj, include_collections=False):
            continue
        if hasattr(obj, "updated_at"):
            obj.updated_at = ts


def check_db_replaced() -> None:
    """Dispose the connection pool if the DB file was replaced (e.g. pnpm reset)."""
    global _last_inode
    current = _get_db_inode()
    if current is not None and _last_inode is not None and current != _last_inode:
        logger.info("DB file replaced (inode changed), disposing connection pool")
        engine.dispose()
    _last_inode = current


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
    # against the CWD — so this breaks when invoked from a different working dir
    # (the start.sh config preflight is such a caller). Pin it to an absolute path
    # next to alembic.ini so migrations work from any cwd.
    alembic_cfg.set_main_option("script_location", str(alembic_ini_path.parent / "alembic"))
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
