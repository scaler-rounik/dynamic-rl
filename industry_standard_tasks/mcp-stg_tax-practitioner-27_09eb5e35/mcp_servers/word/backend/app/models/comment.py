"""Comment model for document collaboration."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Comment(Base):
    """Comment on a document or specific block."""

    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    position_data: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )  # JSON with selection info
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    parent_comment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("comments.id", ondelete="CASCADE"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    document_version_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("document_versions.id", ondelete="SET NULL"), nullable=True
    )
    block_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("blocks.id", ondelete="CASCADE"), nullable=True
    )

    # Relationships
    document = relationship("Document", back_populates="comments")
    user = relationship("User", back_populates="comments")
    block = relationship("Block", back_populates="comments")
    mentions = relationship(
        "CommentMention", back_populates="comment", cascade="all, delete-orphan"
    )
    # Self-referential relationship: parent has many replies
    # One-to-many: parent (remote) -> replies (local via parent_comment_id foreign key)
    replies = relationship(
        "Comment",
        back_populates="parent_comment",
        foreign_keys="[Comment.parent_comment_id]",
    )
    # Many-to-one: reply (local) -> parent (remote via id)
    parent_comment = relationship(
        "Comment",
        back_populates="replies",
        remote_side="[Comment.id]",
        foreign_keys="[Comment.parent_comment_id]",
    )
