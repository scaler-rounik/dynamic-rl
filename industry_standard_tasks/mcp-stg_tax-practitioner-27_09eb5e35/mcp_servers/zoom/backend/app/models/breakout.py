"""Breakout rooms — meeting-scoped sessions, rooms, and per-participant assignments."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class BreakoutSession(Base):
    __tablename__ = "breakout_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # 0 = automatic, 1 = manual, 2 = let participants choose
    mode: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # not_started → open → closed
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="not_started")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    # Monotonic counter so re-adding rooms after deletion produces "Room N+1"
    # rather than recycling the deleted room's ordinal.
    next_room_ordinal: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )


class BreakoutRoom(Base):
    __tablename__ = "breakout_rooms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("breakout_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class BreakoutRoomAssignment(Base):
    __tablename__ = "breakout_room_assignments"
    __table_args__ = (UniqueConstraint("room_id", "participant_id", name="uq_room_participant"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(
        ForeignKey("breakout_rooms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    participant_id: Mapped[int] = mapped_column(
        ForeignKey("meeting_participants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assigned_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    joined_at: Mapped[datetime | None] = mapped_column(DateTime)
