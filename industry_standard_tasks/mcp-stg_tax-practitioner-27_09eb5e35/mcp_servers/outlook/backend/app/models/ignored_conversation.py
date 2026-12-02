"""Ignored conversation model for Outlook clone."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class IgnoredConversation(Base):
    """Represents a conversation that a user has chosen to ignore."""

    __tablename__ = "ignored_conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # Store conversation identifiers to match future messages
    thread_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("threads.id", ondelete="CASCADE"), index=True, nullable=True
    )
    normalized_subject: Mapped[str] = mapped_column(
        String(998), nullable=False, index=True
    )  # Subject without Re:/Fwd: prefixes
    conversation_index: Mapped[str | None] = mapped_column(
        String(512), nullable=True, index=True
    )
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="ignored_conversations")

    def __repr__(self) -> str:
        return (
            f"<IgnoredConversation(id={self.id}, user_id={self.user_id}, "
            f"normalized_subject='{self.normalized_subject[:50]}...')>"
        )
