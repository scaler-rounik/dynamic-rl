"""UserSettings model for storing user preferences."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class UserSettings(Base):
    """Stores user preferences for general settings."""

    __tablename__ = "user_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )

    # Language & Time settings
    language: Mapped[str] = mapped_column(String(20), default="en-US", nullable=False)
    date_format: Mapped[str] = mapped_column(String(20), default="yyyy-MM-dd", nullable=False)
    time_format: Mapped[str] = mapped_column(String(20), default="HH:mm", nullable=False)

    # Search settings
    search_scope: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # 0, 1, 2
    include_deleted_items: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_top_results: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Relationships
    user: Mapped[User] = relationship("User", back_populates="settings")

    def __repr__(self) -> str:
        return f"<UserSettings(id={self.id}, user_id={self.user_id}, language='{self.language}')>"
