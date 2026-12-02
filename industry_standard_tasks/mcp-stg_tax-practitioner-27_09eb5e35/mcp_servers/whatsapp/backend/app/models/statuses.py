"""Status (stories) + view-tracking model."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Status(Base):
    __tablename__ = "statuses"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    sender_user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[str] = mapped_column(String(10), nullable=False)
    text_content: Mapped[Optional[str]] = mapped_column(Text)
    media_url: Mapped[Optional[str]] = mapped_column(String(2048))
    media_mimetype: Mapped[Optional[str]] = mapped_column(String(80))
    media_duration_seconds: Mapped[Optional[int]]
    thumbnail_url: Mapped[Optional[str]] = mapped_column(String(2048))
    background_color: Mapped[Optional[str]] = mapped_column(String(9))
    font: Mapped[Optional[str]] = mapped_column(String(20))
    caption: Mapped[Optional[str]] = mapped_column(String(1024))
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    audience: Mapped[str] = mapped_column(String(32), default="my_contacts", nullable=False)


class StatusView(Base):
    __tablename__ = "status_views"

    status_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("statuses.id", ondelete="CASCADE"), primary_key=True
    )
    viewer_user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    viewed_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
