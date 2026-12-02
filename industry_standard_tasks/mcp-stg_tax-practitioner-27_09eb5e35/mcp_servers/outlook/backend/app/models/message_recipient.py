"""Message recipient model for Outlook clone."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.message import Message


class MessageRecipient(Base):
    """Represents a recipient (To, Cc, Bcc) of an email message."""

    __tablename__ = "message_recipients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("messages.id", ondelete="CASCADE"), index=True, nullable=False
    )
    recipient_email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    recipient_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    recipient_type: Mapped[str] = mapped_column(
        String(10), nullable=False
    )  # 'to', 'cc', 'bcc'
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, nullable=False
    )

    # Relationships
    message: Mapped[Message] = relationship("Message", back_populates="recipients")

    def __repr__(self) -> str:
        return f"<MessageRecipient(id={self.id}, email='{self.recipient_email}', type='{self.recipient_type}')>"
