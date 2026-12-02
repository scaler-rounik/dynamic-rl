"""Message model for Outlook clone."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.attachment import Attachment
    from app.models.folder import Folder
    from app.models.message_category import MessageCategory
    from app.models.message_recipient import MessageRecipient
    from app.models.thread import Thread
    from app.models.user import User


class Message(Base):
    """Represents an individual email message within a thread."""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    folder_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("folders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    thread_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("threads.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sender_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    subject: Mapped[str] = mapped_column(String(998), nullable=False)  # RFC 2822 limit
    body_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    snippet: Mapped[str] = mapped_column(String(255), nullable=False, default="")  # Preview text

    # Status flags
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    is_flagged: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    pinned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=False), nullable=True, index=True
    )  # Timestamp when message was pinned, used for ordering
    flag_type: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )  # 'follow_up', 'review', 'call', etc.
    flag_due_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=False), nullable=True, index=True
    )
    is_draft: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    has_attachments: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Snooze fields
    snoozed_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=False), nullable=True, index=True
    )  # When to unsnooze the message
    original_folder_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("folders.id", ondelete="SET NULL"), nullable=True
    )  # Folder to return to when unsnoozed

    # Outlook-specific fields
    importance: Mapped[str] = mapped_column(
        String(10), default="normal", nullable=False
    )  # 'low', 'normal', 'high'
    sensitivity: Mapped[str] = mapped_column(
        String(20), default="normal", nullable=False
    )  # 'normal', 'personal', 'private', 'confidential'
    conversation_index: Mapped[str | None] = mapped_column(
        String(512), nullable=True
    )  # Outlook threading header

    # Reply chain
    in_reply_to_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("messages.id", ondelete="SET NULL"), nullable=True
    )
    message_type: Mapped[str] = mapped_column(
        String(20), default="new", nullable=False
    )  # 'new', 'reply', 'forward' - tracks if message is a reply or forward

    # Timestamps
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=False), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Relationships
    folder: Mapped[Folder] = relationship("Folder", back_populates="messages", foreign_keys=[folder_id])
    original_folder: Mapped[Folder | None] = relationship(
        "Folder", foreign_keys=[original_folder_id]
    )
    thread: Mapped[Thread] = relationship("Thread", back_populates="messages")
    sender: Mapped[User] = relationship("User", back_populates="sent_messages")
    recipients: Mapped[list[MessageRecipient]] = relationship(
        "MessageRecipient", back_populates="message", cascade="all, delete-orphan"
    )
    attachments: Mapped[list[Attachment]] = relationship(
        "Attachment", back_populates="message", cascade="all, delete-orphan"
    )
    categories: Mapped[list[MessageCategory]] = relationship(
        "MessageCategory", back_populates="message", cascade="all, delete-orphan"
    )
    in_reply_to: Mapped[Message | None] = relationship(
        "Message", remote_side=[id], foreign_keys=[in_reply_to_id]
    )

    def __repr__(self) -> str:
        return (
            f"<Message(id={self.id}, subject='{self.subject[:50]}...', is_draft={self.is_draft})>"
        )
