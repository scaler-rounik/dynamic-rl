"""ColMetadata model - custom column widths and visibility."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.cell_format import CellFormat
    from app.models.sheet import Sheet


class ColMetadata(Base):
    """
    Stores custom column properties.

    Only columns with non-default settings are stored (sparse).
    Columns not in this table use sheet.default_col_width.
    """

    __tablename__ = "col_metadata"

    # Composite primary key
    sheet_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("sheets.id", ondelete="CASCADE"),
        primary_key=True,
    )
    col: Mapped[int] = mapped_column(Integer, primary_key=True)

    # Custom properties
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    format_hash: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("cell_formats.format_hash"),
        nullable=True,
    )

    # Relationships
    sheet: Mapped["Sheet"] = relationship("Sheet", back_populates="col_metadata")
    format: Mapped["CellFormat | None"] = relationship(
        "CellFormat",
        back_populates="col_metadata",
    )

    def __repr__(self) -> str:
        return f"<ColMetadata(sheet='{self.sheet_id}', col={self.col})>"
