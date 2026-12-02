"""Blocked sender model for Outlook clone."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

if TYPE_CHECKING:
    pass


class BlockedSender(Base):
    """Represents a blocked email sender (for phishing/spam blocking)."""

    __tablename__ = "blocked_senders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, nullable=False
    )

    def __repr__(self) -> str:
        return f"<BlockedSender(id={self.id}, email='{self.email}')>"
