"""Comment model - cell-based comments with threading."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.comment_mention import CommentMention
    from app.models.sheet import Sheet
    from app.models.user import User
    from app.models.workbook import Workbook


class Comment(Base):
    """
    Cell-attached comments with threading support.

    Features:
    - Single cell or range attachment
    - Threaded replies via parent_comment_id
    - Resolve/unresolve threads
    - @mentions via comment_mentions table
    """

    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workbook_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workbooks.id", ondelete="CASCADE"),
        nullable=False,
    )
    sheet_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("sheets.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    # Cell reference (supports single cell or range)
    row_start: Mapped[int] = mapped_column(Integer, nullable=False)
    col_start: Mapped[int] = mapped_column(Integer, nullable=False)
    row_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    col_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cell_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Content
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Threading
    parent_comment_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("comments.id", ondelete="CASCADE"),
        nullable=True,
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    # Relationships
    workbook: Mapped["Workbook"] = relationship("Workbook", back_populates="comments")
    sheet: Mapped["Sheet"] = relationship("Sheet", back_populates="comments")
    user: Mapped["User"] = relationship("User", back_populates="comments")
    mentions: Mapped[list["CommentMention"]] = relationship(
        "CommentMention",
        back_populates="comment",
        cascade="all, delete-orphan",
    )
    replies: Mapped[list["Comment"]] = relationship(
        "Comment",
        back_populates="parent_comment",
        foreign_keys=[parent_comment_id],
    )
    parent_comment: Mapped["Comment | None"] = relationship(
        "Comment",
        back_populates="replies",
        remote_side=[id],
        foreign_keys=[parent_comment_id],
    )

    __table_args__ = (
        Index("idx_comments_workbook", "workbook_id"),
        Index("idx_comments_sheet", "sheet_id"),
        Index("idx_comments_cell", "sheet_id", "row_start", "col_start"),
        Index("idx_comments_parent", "parent_comment_id"),
        Index("idx_comments_user", "user_id"),
    )

    def __repr__(self) -> str:
        return f"<Comment(id={self.id}, cell='{self.cell_ref}')>"
