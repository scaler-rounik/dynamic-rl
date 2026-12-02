"""Third-party calendar integrations (Google, Microsoft 365, Exchange)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CalendarIntegration(Base):
    __tablename__ = "calendar_integrations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    account_email: Mapped[str | None] = mapped_column(String(255))
    is_connected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bidirectional_sync: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    show_invited_meetings: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    hide_external_invites: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    auth_expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
