"""Folder model for Outlook clone."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.message import Message
    from app.models.user import User


class Folder(Base):
    """Represents an email folder (Inbox, Sent, custom folders, etc.)."""

    __tablename__ = "folders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )  # NULL = system folder
    parent_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("folders.id", ondelete="CASCADE"), index=True, nullable=True
    )  # Self-referential for nested folders
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(
        String(255), index=True, nullable=False
    )  # INBOX, SENT, DRAFTS, etc.
    folder_type: Mapped[str] = mapped_column(
        String(10), nullable=False
    )  # 'system' or 'user'
    color: Mapped[str | None] = mapped_column(String(50), nullable=True)  # Hex color
    icon: Mapped[str | None] = mapped_column(String(50), nullable=True)  # Icon name
    is_favorite: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )  # Pinned to top
    is_visible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    unread_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )  # Denormalized
    total_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )  # Denormalized
    sort_order: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )  # Manual ordering
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Relationships
    user: Mapped[User | None] = relationship("User", back_populates="folders")
    messages: Mapped[list[Message]] = relationship(
        "Message", back_populates="folder", cascade="all, delete-orphan", foreign_keys="[Message.folder_id]"
    )
    parent: Mapped[Folder | None] = relationship(
        "Folder", remote_side=[id], foreign_keys=[parent_id], back_populates="children"
    )
    children: Mapped[list[Folder]] = relationship(
        "Folder", back_populates="parent", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Folder(id={self.id}, name='{self.name}', type='{self.folder_type}')>"
