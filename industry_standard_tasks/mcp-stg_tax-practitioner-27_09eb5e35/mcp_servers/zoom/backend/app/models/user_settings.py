"""Per-user settings — JSON columns mirror Zoom's nested settings API."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class UserSettings(Base):
    __tablename__ = "user_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    schedule_meeting_json: Mapped[str | None] = mapped_column(Text)
    in_meeting_basic_json: Mapped[str | None] = mapped_column(Text)
    in_meeting_advanced_json: Mapped[str | None] = mapped_column(Text)
    email_notification_json: Mapped[str | None] = mapped_column(Text)
    other_meeting_json: Mapped[str | None] = mapped_column(Text)
    recording_json: Mapped[str | None] = mapped_column(Text)
    ai_companion_json: Mapped[str | None] = mapped_column(Text)
    whiteboard_json: Mapped[str | None] = mapped_column(Text)
    notes_json: Mapped[str | None] = mapped_column(Text)
    clips_json: Mapped[str | None] = mapped_column(Text)
    audio_conferencing_json: Mapped[str | None] = mapped_column(Text)
    mail_calendar_json: Mapped[str | None] = mapped_column(Text)
    general_json: Mapped[str | None] = mapped_column(Text)
    zoom_apps_json: Mapped[str | None] = mapped_column(Text)
    ai_docs_json: Mapped[str | None] = mapped_column(Text)
    tasks_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
