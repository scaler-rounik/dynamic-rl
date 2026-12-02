"""Recordings, recording files, and recording shares."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Recording(Base):
    __tablename__ = "recordings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    uuid: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    meeting_id: Mapped[int | None] = mapped_column(
        ForeignKey("meetings.id", ondelete="SET NULL"), index=True
    )
    host_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    topic: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(
        String(255), nullable=False, default="Recording 1", server_default="Recording 1"
    )
    storage_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    start_time: Mapped[datetime | None] = mapped_column(DateTime)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    total_size_bytes: Mapped[int | None] = mapped_column(Integer)
    share_url: Mapped[str | None] = mapped_column(String(1024))
    password: Mapped[str | None] = mapped_column(String(64))
    has_transcript: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # JSON-encoded {"<segment_index>": "<edited body>"} overrides applied
    # over the on-disk VTT. Null when no segment has been edited.
    transcript_overrides: Mapped[str | None] = mapped_column(Text)
    in_trash: Mapped[int] = mapped_column(Integer, nullable=False, default=0, index=True)
    trashed_at: Mapped[datetime | None] = mapped_column(DateTime)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)


class RecordingFile(Base):
    __tablename__ = "recording_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recording_id: Mapped[int] = mapped_column(
        ForeignKey("recordings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_type: Mapped[str] = mapped_column(String(32), nullable=False)
    file_extension: Mapped[str | None] = mapped_column(String(16))
    file_size_bytes: Mapped[int | None] = mapped_column(Integer)
    download_url: Mapped[str | None] = mapped_column(String(1024))
    play_url: Mapped[str | None] = mapped_column(String(1024))
    recording_type: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="completed")
    in_trash: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    trashed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class RecordingShare(Base):
    __tablename__ = "recording_shares"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recording_id: Mapped[int] = mapped_column(
        ForeignKey("recordings.id", ondelete="CASCADE"), nullable=False
    )
    shared_with_email: Mapped[str | None] = mapped_column(String(255))
    shared_with_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    permission: Mapped[str] = mapped_column(String(16), nullable=False, default="view")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class RecordingChatMessage(Base):
    """A single in-meeting chat message captured for a recording's playback
    panel. `sent_at_seconds` is the offset into the recording so the panel
    can sort messages even when wall-clock timestamps weren't captured."""

    __tablename__ = "recording_chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recording_id: Mapped[int] = mapped_column(
        ForeignKey("recordings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    sender_name: Mapped[str] = mapped_column(String(255), nullable=False)
    sender_initials: Mapped[str] = mapped_column(String(8), nullable=False)
    sender_color: Mapped[str] = mapped_column(String(16), nullable=False)
    timestamp_label: Mapped[str] = mapped_column(String(16), nullable=False)
    sent_at_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )
