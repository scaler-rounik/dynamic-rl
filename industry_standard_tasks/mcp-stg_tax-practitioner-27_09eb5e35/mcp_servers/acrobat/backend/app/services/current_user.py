"""Single source of truth for the active user.

The app is single-user: ``settings.current_user_id`` names the User row
that represents "you" everywhere agreements, folders, signatures, and
uploads are scoped. Every endpoint that needs the active user goes
through ``get_current_user`` so we never read or assume profile data
from anywhere except the DB.

If the row is missing the helper raises 500 — the seed step is what
guarantees it exists, so the absence is a deployment bug, not user error.
"""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.models.user import User


def get_current_user(db: Session) -> User:
    """Return the User row for ``settings.current_user_id``.

    Raises 500 if the row is missing (the seed step is supposed to
    upsert it on every reset).
    """
    user = db.get(User, settings.current_user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Current user is not seeded.",
        )
    return user


def get_current_user_id() -> str:
    """Return just the configured current user id without a DB hit.

    Use this in filter clauses where the goal is to scope a query (e.g.
    ``filter(Folder.user_id == get_current_user_id())``); reach for
    ``get_current_user`` instead when you need the row's name/email.
    """
    return settings.current_user_id
