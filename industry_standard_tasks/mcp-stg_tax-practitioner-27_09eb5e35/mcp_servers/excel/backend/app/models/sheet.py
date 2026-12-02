"""Sheet model - worksheet within a workbook."""

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.cell import Cell
    from app.models.col_metadata import ColMetadata
    from app.models.comment import Comment
    from app.models.conditional_formatting import ConditionalFormattingRule
    from app.models.named_range import NamedRange
    from app.models.note import Note
    from app.models.row_metadata import RowMetadata
    from app.models.workbook import Workbook


def generate_uuid() -> str:
    """Generate a UUID v4 string for sheet ID."""
    return str(uuid.uuid4())


class Sheet(Base):
    """Individual worksheet/tab within a workbook."""

    __tablename__ = "sheets"

    # Use UUID for public entities (per backend_rules.md)
    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=generate_uuid,
    )
    workbook_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workbooks.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, default="Sheet1")
    sheet_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Freeze panes
    frozen_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    frozen_cols: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Default dimensions
    default_row_height: Mapped[int] = mapped_column(Integer, default=21, nullable=False)
    default_col_width: Mapped[int] = mapped_column(Integer, default=100, nullable=False)

    # Visibility and protection
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_protected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Metadata (filters, conditional formatting, etc.)
    metadata_json: Mapped[str | None] = mapped_column("metadata", Text, nullable=True)

    # Soft delete
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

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
    workbook: Mapped["Workbook"] = relationship("Workbook", back_populates="sheets")
    cells: Mapped[list["Cell"]] = relationship(
        "Cell",
        back_populates="sheet",
        cascade="all, delete-orphan",
    )
    row_metadata: Mapped[list["RowMetadata"]] = relationship(
        "RowMetadata",
        back_populates="sheet",
        cascade="all, delete-orphan",
    )
    col_metadata: Mapped[list["ColMetadata"]] = relationship(
        "ColMetadata",
        back_populates="sheet",
        cascade="all, delete-orphan",
    )
    comments: Mapped[list["Comment"]] = relationship(
        "Comment",
        back_populates="sheet",
        cascade="all, delete-orphan",
    )
    named_ranges: Mapped[list["NamedRange"]] = relationship(
        "NamedRange",
        back_populates="sheet",
    )
    notes: Mapped[list["Note"]] = relationship(
        "Note",
        back_populates="sheet",
        cascade="all, delete-orphan",
    )
    conditional_formatting_rules: Mapped[list["ConditionalFormattingRule"]] = relationship(
        "ConditionalFormattingRule",
        back_populates="sheet",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("idx_sheets_workbook", "workbook_id"),
        Index("idx_sheets_order", "workbook_id", "sheet_index"),
        UniqueConstraint("workbook_id", "name", name="uq_sheet_name_per_workbook"),
    )

    def __repr__(self) -> str:
        return f"<Sheet(id='{self.id}', name='{self.name}')>"
