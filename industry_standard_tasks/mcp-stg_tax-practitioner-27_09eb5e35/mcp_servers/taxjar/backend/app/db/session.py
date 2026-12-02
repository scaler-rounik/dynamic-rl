"""Database engine and session configuration."""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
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
