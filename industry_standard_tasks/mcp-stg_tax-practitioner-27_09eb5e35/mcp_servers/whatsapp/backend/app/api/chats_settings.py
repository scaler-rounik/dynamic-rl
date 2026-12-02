"""Chat-settings endpoints — the Settings → Chats section.

Persists every Chats setting on the signed-in user's ``user_preferences`` row.
``GET /chat-settings`` returns the full object; ``PATCH /chat-settings`` applies
a partial update (every control saves immediately, no Save button).

The only name that differs from its column is ``wallpaper`` → ``wallpaper_url``
(WhatsApp Web dark-mode wallpapers are solid hex colours; NULL = default).
"""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.config import get_current_user_id
from app.models import UserPreferences
from app.schemas.whatsapp import ChatSettingsSchema, ChatSettingsUpdate

router = APIRouter(prefix="/v1", tags=["chat-settings"])

# Schema field name → UserPreferences column name. Only ``wallpaper`` differs.
_FIELD_TO_COLUMN: dict[str, str] = {
    "theme": "theme",
    "wallpaper": "wallpaper_url",
    "wallpaper_doodles": "wallpaper_doodles",
    "media_upload_quality": "media_upload_quality",
    "media_autodownload_photos": "media_autodownload_photos",
    "media_autodownload_audio": "media_autodownload_audio",
    "media_autodownload_videos": "media_autodownload_videos",
    "media_autodownload_documents": "media_autodownload_documents",
    "spell_check": "spell_check",
    "replace_text_with_emoji": "replace_text_with_emoji",
    "enter_to_send": "enter_to_send",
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


def _to_schema(prefs: UserPreferences) -> ChatSettingsSchema:
    return ChatSettingsSchema(
        **{field: getattr(prefs, column) for field, column in _FIELD_TO_COLUMN.items()}
    )


@router.get("/chat-settings", response_model=ChatSettingsSchema)
def get_chat_settings(db: Session = DbSession) -> ChatSettingsSchema:
    owner_id = get_current_user_id()
    prefs = _get_or_create_prefs(db, owner_id)
    db.commit()
    return _to_schema(prefs)


@router.patch("/chat-settings", response_model=ChatSettingsSchema)
def update_chat_settings(
    payload: ChatSettingsUpdate, db: Session = DbSession
) -> ChatSettingsSchema:
    owner_id = get_current_user_id()
    prefs = _get_or_create_prefs(db, owner_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(prefs, _FIELD_TO_COLUMN[field], value)
    db.commit()
    db.refresh(prefs)
    return _to_schema(prefs)
