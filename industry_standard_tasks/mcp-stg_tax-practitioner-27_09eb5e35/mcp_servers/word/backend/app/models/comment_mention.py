"""Comment mention model for user notifications."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class CommentMention(Base):
    """User mentioned in a comment."""

    __tablename__ = "comment_mentions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    comment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("comments.id", ondelete="CASCADE"), nullable=False
    )
    entity_type: Mapped[str | None] = mapped_column(String(32), nullable=True)  # user, team, etc.
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    meta: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON metadata

    # Relationships
    comment = relationship("Comment", back_populates="mentions")

    # Dynamic property to get the mentioned user
    # Note: We don't use a direct ForeignKey relationship because entity_id can point to different entity types
    @property
    def user(self) -> "User | None":
        """
        Get the mentioned user if entity_type is 'user'.

        First checks for cached user data (set by _load_mention_users),
        otherwise queries the database.
        """
        # Check for cached user first (set by service layer for performance)
        if hasattr(self, "_user_cache"):
            return self._user_cache

        # Fallback to database query if not cached
        if self.entity_type == "user" and self.entity_id:
            from sqlalchemy.orm import object_session

            session = object_session(self)
            if session:
                from app.models.user import User

                return session.query(User).filter(User.id == self.entity_id).first()
        return None
