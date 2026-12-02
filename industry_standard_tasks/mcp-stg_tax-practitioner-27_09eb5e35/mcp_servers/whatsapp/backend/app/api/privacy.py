"""Privacy-settings endpoints — the Settings → Privacy section.

Persists every setting on the signed-in user's ``user_preferences`` row.
``GET /privacy-settings`` returns the full object; ``PATCH /privacy-settings``
applies a partial update (selections save immediately, no Save button).

Status-privacy and blocked contacts have their own endpoints
(``/status/privacy`` and ``/contacts/blocked``); they are not duplicated here.
"""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.config import get_current_user_id
from app.models import UserPreferences
from app.schemas.whatsapp import PrivacySettingsSchema, PrivacySettingsUpdate

router = APIRouter(prefix="/v1", tags=["privacy"])

# Schema field name → UserPreferences column name. Most differ only by the
# ``privacy_`` prefix; the booleans/timer map 1:1 except read_receipts.
_FIELD_TO_COLUMN: dict[str, str] = {
    "last_seen": "privacy_last_seen",
    "last_seen_excluded": "privacy_last_seen_excluded",
    "online": "privacy_online",
    "profile_photo": "privacy_profile_photo",
    "profile_photo_excluded": "privacy_profile_photo_excluded",
    "about": "privacy_about",
    "about_excluded": "privacy_about_excluded",
    "read_receipts": "read_receipts_enabled",
    "default_message_timer": "default_message_timer",
    "groups": "privacy_groups",
    "groups_excluded": "privacy_groups_excluded",
    "app_lock_enabled": "app_lock_enabled",
    "block_unknown_messages": "block_unknown_messages",
    "disable_link_previews": "disable_link_previews",
}


def _get_or_create_prefs(db: Session, owner_id: str) -> UserPreferences:
    prefs = (
        db.query(UserPreferences)
        .filter(UserPreferences.user_id == owner_id)
        .one_or_none()
    )
    if prefs is None:
        prefs = UserPreferences(user_id=owner_id)
        db.add(prefs)
        db.flush()
    return prefs


def _to_schema(prefs: UserPreferences) -> PrivacySettingsSchema:
    return PrivacySettingsSchema(
        **{field: getattr(prefs, column) for field, column in _FIELD_TO_COLUMN.items()}
    )


@router.get("/privacy-settings", response_model=PrivacySettingsSchema)
def get_privacy_settings(db: Session = DbSession) -> PrivacySettingsSchema:
    owner_id = get_current_user_id()
    prefs = _get_or_create_prefs(db, owner_id)
    db.commit()
    return _to_schema(prefs)


@router.patch("/privacy-settings", response_model=PrivacySettingsSchema)
def update_privacy_settings(
    payload: PrivacySettingsUpdate, db: Session = DbSession
) -> PrivacySettingsSchema:
    owner_id = get_current_user_id()
    prefs = _get_or_create_prefs(db, owner_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(prefs, _FIELD_TO_COLUMN[field], value)
    db.commit()
    db.refresh(prefs)
    return _to_schema(prefs)
