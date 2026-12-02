"""RowMetadata model - custom row heights and visibility."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.cell_format import CellFormat
    from app.models.sheet import Sheet


class RowMetadata(Base):
    """
    Stores custom row properties.

    Only rows with non-default settings are stored (sparse).
    Rows not in this table use sheet.default_row_height.
    """

    __tablename__ = "row_metadata"

    # Composite primary key
    sheet_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("sheets.id", ondelete="CASCADE"),
        primary_key=True,
    )
    row: Mapped[int] = mapped_column(Integer, primary_key=True)

    # Custom properties
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    format_hash: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("cell_formats.format_hash"),
        nullable=True,
    )

    # Relationships
    sheet: Mapped["Sheet"] = relationship("Sheet", back_populates="row_metadata")
    format: Mapped["CellFormat | None"] = relationship(
        "CellFormat",
        back_populates="row_metadata",
    )

    def __repr__(self) -> str:
        return f"<RowMetadata(sheet='{self.sheet_id}', row={self.row})>"
