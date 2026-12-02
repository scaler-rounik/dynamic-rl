"""Shared FastAPI dependencies."""

from collections.abc import Generator

from fastapi import Depends, HTTPException, status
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


def get_current_user_id(db: Session) -> int:
    """The mailbox every request acts as — there is no sign-in step.

    The id comes from config.yaml `apps.<app>.login.user_id` (surfaced as
    settings.current_user_id); the row is looked up so a config pointing at a
    user that isn't seeded fails loudly instead of silently writing orphans.
    """
    user = db.get(User, settings.current_user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No user found in the database",
        )
    return user.id
