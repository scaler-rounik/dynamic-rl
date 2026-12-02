"""Meetings and their child entities."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.db.base import Base


def _normalize_email(value: str | None) -> str | None:
    """Lowercase + strip emails so the case-sensitive SQLite UNIQUE collation
    treats `Foo@X.com` and `foo@x.com` as the same value."""
    if value is None:
        return None
    return value.strip().lower()


class Meeting(Base):
    __tablename__ = "meetings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meeting_id: Mapped[str] = mapped_column(String(16), nullable=False, unique=True, index=True)
    host_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_host_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    topic: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="waiting", index=True
    )
    start_time: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=40)
    time_zone: Mapped[str | None] = mapped_column(String(64))
    is_recurring: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recurrence_rule: Mapped[str | None] = mapped_column(Text)
    join_url: Mapped[str | None] = mapped_column(String(1024))
    invite_link: Mapped[str | None] = mapped_column(String(1024))
    passcode: Mapped[str | None] = mapped_column(String(32))
    encrypted_passcode: Mapped[str | None] = mapped_column(String(255))
    is_pmi: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    waiting_room: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    require_authentication: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    registration_required: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    auto_recording: Mapped[str] = mapped_column(String(16), nullable=False, default="none")
    join_before_host: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mute_upon_entry: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    approval_type: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    region_block: Mapped[str | None] = mapped_column(Text)
    region_block_mode: Mapped[str] = mapped_column(String(8), nullable=False, default="block")
    region_block_countries: Mapped[str | None] = mapped_column(Text)
    template_id: Mapped[int | None] = mapped_column(
        ForeignKey("meeting_templates.id", ondelete="SET NULL")
    )
    whiteboard_id: Mapped[str | None] = mapped_column(String(64))
    alternative_hosts: Mapped[str | None] = mapped_column(Text)
    meeting_chat_continuous: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    my_notes_share: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    host_video_on: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    participant_video_on: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    host_tools_lock_meeting: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    host_tools_waiting_room: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    host_tools_hide_profile_pictures: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    host_tools_allow_share_screen: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1
    )
    host_tools_allow_chat: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    host_tools_allow_rename: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    host_tools_allow_unmute: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    host_tools_allow_start_video: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    host_tools_allow_share_whiteboards: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    host_tools_allow_request_cloud_recording: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1
    )
    audio_options: Mapped[str] = mapped_column(String(16), nullable=False, default="both")
    encryption: Mapped[str] = mapped_column(String(16), nullable=False, default="enhanced")
    enable_language_interpretation: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sign_language_interpretation: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ai_auto_start: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ai_auto_start_questions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ai_auto_start_summary: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ai_summary_template: Mapped[str] = mapped_column(
        String(64), nullable=False, default="general_template"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)


class MeetingInvitee(Base):
    __tablename__ = "meeting_invitees"
    __table_args__ = (UniqueConstraint("meeting_id", "email", name="uq_meeting_invitee_email"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str | None] = mapped_column(String(255))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    response: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    invited_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)

    @validates("email")
    def _normalize_email(self, _key: str, value: str | None) -> str | None:
        return _normalize_email(value)


class MeetingAlternativeHost(Base):
    __tablename__ = "meeting_alternative_hosts"
    __table_args__ = (
        UniqueConstraint("meeting_id", "user_id", name="uq_meeting_alternative_host"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )


class MeetingParticipant(Base):
    __tablename__ = "meeting_participants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255))
    join_time: Mapped[datetime | None] = mapped_column(DateTime)
    leave_time: Mapped[datetime | None] = mapped_column(DateTime)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="attendee")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="in_meeting")
    mic_on: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    video_on: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    nvf_status: Mapped[str | None] = mapped_column(String(16), nullable=True)


class MeetingReaction(Base):
    __tablename__ = "meeting_reactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    participant_id: Mapped[int | None] = mapped_column(
        ForeignKey("meeting_participants.id", ondelete="SET NULL"), nullable=True
    )
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    sender_name: Mapped[str] = mapped_column(String(255), nullable=False)
    emoji: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, index=True
    )


class MeetingMessage(Base):
    __tablename__ = "meeting_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender_participant_id: Mapped[int | None] = mapped_column(
        ForeignKey("meeting_participants.id", ondelete="SET NULL")
    )
    sender_name: Mapped[str] = mapped_column(String(255), nullable=False)
    recipient: Mapped[str] = mapped_column(String(64), nullable=False, default="Everyone")
    body: Mapped[str] = mapped_column(Text, nullable=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("meeting_messages.id", ondelete="CASCADE"), nullable=True
    )
    edited_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class MeetingRegistrant(Base):
    __tablename__ = "meeting_registrants"
    __table_args__ = (
        UniqueConstraint("meeting_id", "email", name="uq_meeting_registrant_meeting_email"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    first_name: Mapped[str | None] = mapped_column(String(255))
    last_name: Mapped[str | None] = mapped_column(String(255))
    organization: Mapped[str | None] = mapped_column(String(255))
    custom_fields_json: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    registered_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )

    @validates("email")
    def _normalize_email(self, _key: str, value: str | None) -> str | None:
        return _normalize_email(value)


class MeetingAttachment(Base):
    __tablename__ = "meeting_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size: Mapped[int | None] = mapped_column(Integer)
    file_type: Mapped[str | None] = mapped_column(String(64))
    file_url: Mapped[str | None] = mapped_column(String(1024))
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )


class MeetingInterpretation(Base):
    __tablename__ = "meeting_interpretation"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False
    )
    interpreter_email: Mapped[str] = mapped_column(String(255), nullable=False)
    languages_json: Mapped[str | None] = mapped_column(Text)
    is_sign_language: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class MeetingPoll(Base):
    __tablename__ = "meeting_polls"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    questions_json: Mapped[str] = mapped_column(Text, nullable=False)
    anonymous: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class MeetingQA(Base):
    __tablename__ = "meeting_qa"
    __table_args__ = (UniqueConstraint("meeting_id", name="uq_meeting_qa_meeting"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False
    )
    enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    allow_anonymous: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    allow_attendee_view: Mapped[str] = mapped_column(String(16), nullable=False, default="all")
