"""Shared FastAPI dependencies."""

from collections.abc import Generator

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.db.session import SessionLocal
from app.models.user import User


def get_db() -> Generator[Session, None, None]:
    """Yield a database session for the request scope."""

    session: Session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


DbSession = Depends(get_db)


def get_current_user(db: Session = Depends(get_db)) -> User:
    """Return the active user identified by RL_ENV_CURRENT_USER_ID."""

    if not settings.current_user_id:
        raise HTTPException(
            status_code=500,
            detail="RL_ENV_CURRENT_USER_ID is not configured",
        )

    user = (
        db.query(User)
        .filter(User.id == settings.current_user_id, User.deleted_at.is_(None))
        .first()
    )
    if user is None:
        raise HTTPException(status_code=500, detail="Current user not found in database")
    return user


CurrentUser = Depends(get_current_user)
