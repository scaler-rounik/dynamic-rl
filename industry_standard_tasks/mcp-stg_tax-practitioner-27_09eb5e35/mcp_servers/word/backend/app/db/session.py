"""Database engine and session configuration."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings

DATABASE_URL = f"sqlite+pysqlite:///{settings.database_path}"

engine = create_engine(
    DATABASE_URL,
    echo=False,
    future=True,
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    """
    Initialize database tables.

    NOTE: Table creation is now handled by Alembic migrations.
    This function is kept for backward compatibility but does nothing.
    Use 'alembic upgrade head' to create/update database schema.
    """
    # Table creation moved to Alembic migrations
    # Base.metadata.create_all(bind=engine)
    pass
