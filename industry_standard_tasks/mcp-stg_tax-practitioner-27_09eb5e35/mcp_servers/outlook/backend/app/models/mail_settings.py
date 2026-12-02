"""MailSettings model for storing general mail preferences (customize actions, smart suggestions, attachments)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class MailSettings(Base):
    """Stores user preferences for general mail settings (customize actions, smart suggestions, attachments)."""

    __tablename__ = "mail_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )

    # ===== Quick Actions (MailCustomizeActions) =====
    # Stored as JSON-like structure for flexibility
    quick_action_move_to_folder: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    quick_action_mark_read_unread: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    quick_action_flag: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    quick_action_pin: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    quick_action_archive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    quick_action_delete: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Swipe actions: 'delete', 'archive', 'markReadUnread', 'flag', 'pin', 'none'
    swipe_right: Mapped[str] = mapped_column(String(30), default="markReadUnread", nullable=False)
    swipe_left: Mapped[str] = mapped_column(String(30), default="delete", nullable=False)

    # ===== Smart Suggestions (MailSmartSuggestions) =====
    show_suggested_replies: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # ===== Attachments (MailAttachments) =====
    warn_missing_attachment: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Relationships
    user: Mapped[User] = relationship("User", back_populates="mail_settings")

    def __repr__(self) -> str:
        return f"<MailSettings(id={self.id}, user_id={self.user_id})>"

    def get_quick_actions(self) -> dict[str, bool]:
        """Return quick actions as a dictionary."""
        return {
            "moveToFolder": self.quick_action_move_to_folder,
            "markReadUnread": self.quick_action_mark_read_unread,
            "flag": self.quick_action_flag,
            "pin": self.quick_action_pin,
            "archive": self.quick_action_archive,
            "delete": self.quick_action_delete,
        }

    def set_quick_actions(self, actions: dict[str, bool]) -> None:
        """Set quick actions from a dictionary."""
        if "moveToFolder" in actions:
            self.quick_action_move_to_folder = actions["moveToFolder"]
        if "markReadUnread" in actions:
            self.quick_action_mark_read_unread = actions["markReadUnread"]
        if "flag" in actions:
            self.quick_action_flag = actions["flag"]
        if "pin" in actions:
            self.quick_action_pin = actions["pin"]
        if "archive" in actions:
            self.quick_action_archive = actions["archive"]
        if "delete" in actions:
            self.quick_action_delete = actions["delete"]
