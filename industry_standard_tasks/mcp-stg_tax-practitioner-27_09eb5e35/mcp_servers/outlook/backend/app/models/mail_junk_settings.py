"""MailJunkSettings model for storing junk email preferences."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class MailJunkSettings(Base):
    """Stores user preferences for junk email settings."""

    __tablename__ = "mail_junk_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )

    # Incoming mail handling: 'Standard', 'Strict'
    junk_handling: Mapped[str] = mapped_column(String(20), default="Standard", nullable=False)

    # Security options
    block_attachments: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    trust_contacts: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Senders lists stored as JSON arrays (comma-separated strings for simplicity)
    # Safe senders and domains
    safe_senders: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # Blocked senders and domains
    blocked_senders: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # Safe mailing lists
    safe_mailing_lists: Mapped[str] = mapped_column(Text, default="", nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Relationships
    user: Mapped[User] = relationship("User", back_populates="mail_junk_settings")

    def __repr__(self) -> str:
        return f"<MailJunkSettings(id={self.id}, user_id={self.user_id})>"

    def get_safe_senders_list(self) -> list[str]:
        """Return safe senders as a list."""
        if not self.safe_senders:
            return []
        return [s.strip() for s in self.safe_senders.split(",") if s.strip()]

    def set_safe_senders_list(self, senders: list[str]) -> None:
        """Set safe senders from a list."""
        self.safe_senders = ",".join(senders)

    def get_blocked_senders_list(self) -> list[str]:
        """Return blocked senders as a list."""
        if not self.blocked_senders:
            return []
        return [s.strip() for s in self.blocked_senders.split(",") if s.strip()]

    def set_blocked_senders_list(self, senders: list[str]) -> None:
        """Set blocked senders from a list."""
        self.blocked_senders = ",".join(senders)

    def get_safe_mailing_lists_list(self) -> list[str]:
        """Return safe mailing lists as a list."""
        if not self.safe_mailing_lists:
            return []
        return [s.strip() for s in self.safe_mailing_lists.split(",") if s.strip()]

    def set_safe_mailing_lists_list(self, lists: list[str]) -> None:
        """Set safe mailing lists from a list."""
        self.safe_mailing_lists = ",".join(lists)
