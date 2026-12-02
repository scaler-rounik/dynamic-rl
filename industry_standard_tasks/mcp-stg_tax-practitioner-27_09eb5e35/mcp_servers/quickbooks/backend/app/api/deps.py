"""Shared FastAPI dependencies."""

from collections.abc import Generator

from fastapi import Depends
from sqlalchemy.orm import Session

from app.db.session import SessionLocal, check_db_replaced


def get_db() -> Generator[Session, None, None]:
    """Yield a database session for the request scope."""
    check_db_replaced()
    session: Session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


DbSession = Depends(get_db)
