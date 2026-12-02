"""Attachment model for Outlook clone."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.message import Message


class Attachment(Base):
    """Represents a file attachment on an email message."""

    __tablename__ = "attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("messages.id", ondelete="CASCADE"), index=True, nullable=False
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)  # MIME type
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    file_data: Mapped[str] = mapped_column(Text, nullable=False)  # Base64 encoded file content
    is_inline: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )  # Inline images
    content_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )  # For inline images (cid:)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, nullable=False
    )

    # Relationships
    message: Mapped[Message] = relationship("Message", back_populates="attachments")

    def __repr__(self) -> str:
        return f"<Attachment(id={self.id}, filename='{self.filename}', size={self.size_bytes})>"
