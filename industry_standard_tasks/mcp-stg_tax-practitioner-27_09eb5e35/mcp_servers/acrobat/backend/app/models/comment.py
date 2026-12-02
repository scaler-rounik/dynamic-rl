"""Comments + replies attached to a stored file."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Comment(Base):
    """A user-authored comment (or reply) attached to a single file.

    Replies are modeled as comments with ``parent_id`` set to the parent
    comment. The CASCADE on parent_id deletes a whole thread when its
    root comment is removed; the CASCADE on file_id removes every
    comment for a file when the file itself is hard-deleted.

    We deliberately don't model the parent/children relationship with a
    SQLAlchemy `relationship()` — the comments endpoint loads everything
    for a file in one SELECT and groups parents → replies in Python,
    which keeps the ORM mapping flat and avoids a self-referential lazy
    load on every read.
    """

    __tablename__ = "comments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    file_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("uploaded_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    parent_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("comments.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    author_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )
