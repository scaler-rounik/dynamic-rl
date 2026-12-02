"""Notification-settings endpoints — the Settings → Notifications section.

Persists every toggle on the signed-in user's ``user_preferences`` row.
``GET /notification-settings`` returns the full object; ``PATCH
/notification-settings`` applies a partial update (toggles save immediately, no
Save button). Mirrors the Privacy-settings endpoints.
"""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.config import get_current_user_id
from app.models import UserPreferences
from app.schemas.whatsapp import NotificationSettingsSchema, NotificationSettingsUpdate

router = APIRouter(prefix="/v1", tags=["notifications"])

# Schema field name → UserPreferences column name. All notification columns
# share the ``notif_`` prefix.
_FIELD_TO_COLUMN: dict[str, str] = {
    "messages_show": "notif_messages_show",
    "messages_reactions": "notif_messages_reactions",
    "messages_sound": "notif_messages_sound",
    "groups_show": "notif_groups_show",
    "groups_reactions": "notif_groups_reactions",
    "groups_sound": "notif_groups_sound",
    "status_show": "notif_status_show",
    "status_reactions": "notif_status_reactions",
    "status_sound": "notif_status_sound",
    "show_previews": "notif_show_previews",
    "outgoing_sounds": "notif_outgoing_sounds",
    "background_sync": "notif_background_sync",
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


def _to_schema(prefs: UserPreferences) -> NotificationSettingsSchema:
    return NotificationSettingsSchema(
        **{field: getattr(prefs, column) for field, column in _FIELD_TO_COLUMN.items()}
    )


@router.get("/notification-settings", response_model=NotificationSettingsSchema)
def get_notification_settings(db: Session = DbSession) -> NotificationSettingsSchema:
    owner_id = get_current_user_id()
    prefs = _get_or_create_prefs(db, owner_id)
    db.commit()
    return _to_schema(prefs)


@router.patch("/notification-settings", response_model=NotificationSettingsSchema)
def update_notification_settings(
    payload: NotificationSettingsUpdate, db: Session = DbSession
) -> NotificationSettingsSchema:
    owner_id = get_current_user_id()
    prefs = _get_or_create_prefs(db, owner_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(prefs, _FIELD_TO_COLUMN[field], value)
    db.commit()
    db.refresh(prefs)
    return _to_schema(prefs)
