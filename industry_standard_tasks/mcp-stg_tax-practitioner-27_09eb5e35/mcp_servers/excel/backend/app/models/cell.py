"""Cell model - sparse storage for non-empty cells only."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.cell_format import CellFormat
    from app.models.cell_version import CellVersion
    from app.models.sheet import Sheet


class Cell(Base):
    """
    SPARSE STORAGE: Only non-empty cells are stored in the database.

    Empty cells are represented by absence of a row.
    This design supports 100,000+ rows efficiently because:
    - Most spreadsheets are sparse (< 10% cells have data)
    - Viewport queries only fetch visible cells
    - Batch operations update multiple cells in single transaction

    Data Types:
    - string: Text values
    - number: Numeric values (stored as string, parsed on read)
    - boolean: TRUE/FALSE
    - date: Date/time values (ISO 8601 string)
    - error: Formula errors (#DIV/0!, #REF!, etc.)
    - formula: Cell contains a formula
    """

    __tablename__ = "cells"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sheet_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("sheets.id", ondelete="CASCADE"),
        nullable=False,
    )
    row: Mapped[int] = mapped_column(Integer, nullable=False)
    col: Mapped[int] = mapped_column(Integer, nullable=False)

    # Value storage
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    formula: Mapped[str | None] = mapped_column(Text, nullable=True)
    display_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_type: Mapped[str] = mapped_column(String(32), default="string", nullable=False)

    # Deduplication
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    format_hash: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("cell_formats.format_hash"),
        nullable=True,
    )

    # Metadata
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    hyperlink: Mapped[str | None] = mapped_column(Text, nullable=True)
    dv: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timestamps
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    # Relationships
    sheet: Mapped["Sheet"] = relationship("Sheet", back_populates="cells")
    format: Mapped["CellFormat | None"] = relationship("CellFormat", back_populates="cells")
    versions: Mapped[list["CellVersion"]] = relationship(
        "CellVersion",
        back_populates="cell",
        cascade="save-update, merge",
        passive_deletes=True,
    )

    __table_args__ = (
        Index("idx_cell_sheet_row_col", "sheet_id", "row", "col", unique=True),
        Index("idx_cell_sheet_row", "sheet_id", "row"),
        Index("idx_cell_content_hash", "content_hash"),
        Index("idx_cell_format_hash", "format_hash"),
    )

    def __repr__(self) -> str:
        return f"<Cell(id={self.id}, sheet='{self.sheet_id}', row={self.row}, col={self.col})>"
