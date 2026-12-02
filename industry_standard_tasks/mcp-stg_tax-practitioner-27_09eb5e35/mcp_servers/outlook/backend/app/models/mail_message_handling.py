"""MailMessageHandling model for storing message handling preferences."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class MailMessageHandling(Base):
    """Stores user preferences for message handling settings."""

    __tablename__ = "mail_message_handling"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )

    # Message options
    empty_deleted_items: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Mark as read: 'Instant', 'Delayed', 'OnSelectionChange', 'Never'
    mark_as_read_option: Mapped[str] = mapped_column(
        String(30), default="OnSelectionChange", nullable=False
    )
    mark_as_read_delay: Mapped[int] = mapped_column(Integer, default=5, nullable=False)  # 1-30 seconds
    keep_unread_in_filter: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Read receipts: 'DoNotAutomaticallySend', 'AlwaysSend', 'NeverSend'
    read_receipt_option: Mapped[str] = mapped_column(
        String(30), default="DoNotAutomaticallySend", nullable=False
    )

    # Shopping
    show_shopping_links: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Action confirmations
    confirm_actions: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Translation: 'Automatic', 'Suggest', 'Never'
    translation_option: Mapped[str] = mapped_column(String(20), default="Suggest", nullable=False)
    translate_to_language: Mapped[str] = mapped_column(String(50), default="English", nullable=False)

    # Excluded languages stored as comma-separated string
    excluded_languages: Mapped[str] = mapped_column(Text, default="Croatian,English", nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Relationships
    user: Mapped[User] = relationship("User", back_populates="mail_message_handling")

    def __repr__(self) -> str:
        return f"<MailMessageHandling(id={self.id}, user_id={self.user_id})>"

    def get_excluded_languages_list(self) -> list[str]:
        """Return excluded languages as a list."""
        if not self.excluded_languages:
            return []
        return [lang.strip() for lang in self.excluded_languages.split(",") if lang.strip()]

    def set_excluded_languages_list(self, languages: list[str]) -> None:
        """Set excluded languages from a list."""
        self.excluded_languages = ",".join(languages)
