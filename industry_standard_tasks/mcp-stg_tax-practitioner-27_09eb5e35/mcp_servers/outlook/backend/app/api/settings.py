"""User Settings API endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.models.user_settings import UserSettings
from app.schemas.user_settings import UserSettingsResponse, UserSettingsUpdate

router = APIRouter(prefix="/settings", tags=["settings"])


def get_or_create_settings(db: Session, user_id: int) -> UserSettings:
    """Get existing settings or create with defaults."""
    settings = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()
    if not settings:
        settings = UserSettings(user_id=user_id)
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


@router.get("", response_model=UserSettingsResponse)
def get_settings(
    db: Session = Depends(get_db),
) -> UserSettingsResponse:
    """Get user settings (auto-creates with defaults if not exists)."""
    user_id = get_current_user_id(db)
    settings = get_or_create_settings(db, user_id)
    return UserSettingsResponse.model_validate(settings)


@router.patch("", response_model=UserSettingsResponse)
def update_settings(
    payload: UserSettingsUpdate,
    db: Session = Depends(get_db),
) -> UserSettingsResponse:
    """Update user settings (partial update)."""
    user_id = get_current_user_id(db)
    settings = get_or_create_settings(db, user_id)

    # Update fields if provided
    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(settings, field, value)

    db.commit()
    db.refresh(settings)

    return UserSettingsResponse.model_validate(settings)
