"""Message category junction model for Outlook clone."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.message import Message


class MessageCategory(Base):
    """Junction table linking messages to categories (many-to-many)."""

    __tablename__ = "message_categories"
    __table_args__ = (UniqueConstraint("message_id", "category_id", name="uq_message_category"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("messages.id", ondelete="CASCADE"), index=True, nullable=False
    )
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="CASCADE"), index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, nullable=False
    )

    # Relationships
    message: Mapped[Message] = relationship("Message", back_populates="categories")
    category: Mapped[Category] = relationship("Category", back_populates="message_categories")

    def __repr__(self) -> str:
        return f"<MessageCategory(message_id={self.message_id}, category_id={self.category_id})>"
