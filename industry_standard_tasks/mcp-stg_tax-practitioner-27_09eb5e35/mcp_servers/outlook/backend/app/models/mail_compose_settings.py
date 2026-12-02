"""MailComposeSettings model for storing compose and reply preferences."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class MailComposeSettings(Base):
    """Stores user preferences for compose and reply settings."""

    __tablename__ = "mail_compose_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )

    # Message format
    always_show_bcc: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    always_show_from: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Compose format: 'HTML', 'Plain text'
    compose_format: Mapped[str] = mapped_column(String(20), default="HTML", nullable=False)

    # Font settings
    selected_font: Mapped[str] = mapped_column(String(100), default="Aptos", nullable=False)
    selected_font_size: Mapped[str] = mapped_column(String(10), default="12", nullable=False)
    is_bold: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_italic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_underline: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    font_color: Mapped[str] = mapped_column(String(20), default="#000000", nullable=False)

    # Cut, copy, paste options: 'Keep source formatting', 'Merge formatting', 'Keep text only'
    paste_from_emails: Mapped[str] = mapped_column(
        String(50), default="Keep source formatting", nullable=False
    )
    paste_from_other_apps: Mapped[str] = mapped_column(
        String(50), default="Merge formatting", nullable=False
    )

    # Reply option: 'Reply', 'ReplyAll'
    reply_option: Mapped[str] = mapped_column(String(20), default="ReplyAll", nullable=False)

    # Link preview
    preview_links_in_email: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Undo send (0-30 seconds)
    undo_send_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Commas to separate recipients
    use_commas_as_separators: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Joyful animations in reading pane
    show_joyful_animations: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Microsoft Edge Autofill
    edge_autofill_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Relationships
    user: Mapped[User] = relationship("User", back_populates="mail_compose_settings")

    def __repr__(self) -> str:
        return f"<MailComposeSettings(id={self.id}, user_id={self.user_id})>"
