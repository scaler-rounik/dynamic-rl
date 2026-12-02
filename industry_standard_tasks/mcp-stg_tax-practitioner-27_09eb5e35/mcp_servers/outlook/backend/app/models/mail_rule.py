"""Mail Rule model for Outlook clone."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class MailRule(Base):
    """Represents an inbox rule for automatic email handling."""

    __tablename__ = "mail_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(320), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    stop_processing: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # JSON-encoded arrays for conditions, actions, and exceptions
    conditions: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    actions: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    exceptions: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Ordering for rule priority
    order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Relationships
    user: Mapped[User] = relationship("User", back_populates="mail_rules")

    def __repr__(self) -> str:
        return f"<MailRule(id={self.id}, name='{self.name}', enabled={self.enabled})>"
