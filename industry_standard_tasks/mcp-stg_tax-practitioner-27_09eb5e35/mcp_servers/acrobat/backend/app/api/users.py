"""User profile endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models import User
from app.schemas.users import UserListResponse, UserSchema
from app.services.current_user import get_current_user, get_current_user_id

router = APIRouter(prefix="/v1/users", tags=["users"])


@router.get("/me", response_model=UserSchema)
def me(db: Session = DbSession) -> UserSchema:
    """Return the profile of the currently logged-in user."""
    user = get_current_user(db)
    return UserSchema(id=user.id, name=user.name, email=user.email)


@router.get("", response_model=UserListResponse)
def list_collaborators(db: Session = DbSession) -> UserListResponse:
    """Return every other seeded user — the candidate pool for @-mentions
    in comments, share dialogs, and any future collaborator picker.

    The current user is excluded since you don't mention yourself. Sorted
    alphabetically by name so the picker is stable across sessions.
    """
    rows = (
        db.query(User)
        .filter(User.id != get_current_user_id())
        .order_by(User.name.asc())
        .all()
    )
    return UserListResponse(
        items=[UserSchema(id=u.id, name=u.name, email=u.email) for u in rows]
    )
