"""User profile endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.user import UserProfileRead, UserProfileUpdate
from app.services import user_service

router = APIRouter(prefix="/v1/users", tags=["users"])


@router.get("/me", response_model=UserProfileRead)
def get_me(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UserProfileRead:
    return user_service.get_profile(db, user_id=current_user.id)


@router.patch("/me", response_model=UserProfileRead)
def update_me(
    payload: UserProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UserProfileRead:
    return user_service.update_profile(
        db, user_id=current_user.id, payload=payload
    )
