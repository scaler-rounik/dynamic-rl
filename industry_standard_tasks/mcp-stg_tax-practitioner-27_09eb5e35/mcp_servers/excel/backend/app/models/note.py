"""Note model - cell-based notes (yellow sticky notes)."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.sheet import Sheet
    from app.models.user import User
    from app.models.workbook import Workbook


class Note(Base):
    """
    Cell-attached notes (Excel yellow sticky notes).

    Unlike comments, notes are simple text annotations on cells
    without threading, mentions, or resolve functionality.
    """

    __tablename__ = "notes"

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

    # Cell location
    row: Mapped[int] = mapped_column(Integer, nullable=False)
    col: Mapped[int] = mapped_column(Integer, nullable=False)
    cell_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Content
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")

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
    workbook: Mapped["Workbook"] = relationship("Workbook", back_populates="notes")
    sheet: Mapped["Sheet"] = relationship("Sheet", back_populates="notes")
    user: Mapped["User"] = relationship("User", back_populates="notes")

    __table_args__ = (
        Index("idx_notes_workbook", "workbook_id"),
        Index("idx_notes_sheet", "sheet_id"),
        Index("idx_notes_cell", "sheet_id", "row", "col", unique=True),
        Index("idx_notes_user", "user_id"),
    )

    def __repr__(self) -> str:
        return f"<Note(id={self.id}, cell='{self.cell_ref}')>"
