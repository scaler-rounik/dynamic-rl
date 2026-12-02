"""CellFormat model - deduplicated styling with content-addressable storage."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.cell import Cell
    from app.models.col_metadata import ColMetadata
    from app.models.row_metadata import RowMetadata


class CellFormat(Base):
    """
    Content-addressable storage for cell formats (like Git).

    Stores unique cell formats once, referenced by hash.
    Dramatically reduces storage for spreadsheets with repeated styling.

    format_data JSON structure:
    {
        "font": {
            "name": "Arial",
            "size": 11,
            "bold": false,
            "italic": false,
            "underline": false,
            "strikethrough": false,
            "color": "#000000"
        },
        "fill": {
            "type": "solid",
            "color": "#FFFFFF",
            "patternColor": null
        },
        "border": {
            "top": {"style": "thin", "color": "#000000"},
            "right": {"style": "thin", "color": "#000000"},
            "bottom": {"style": "thin", "color": "#000000"},
            "left": {"style": "thin", "color": "#000000"}
        },
        "alignment": {
            "horizontal": "left",
            "vertical": "bottom",
            "wrapText": false,
            "textRotation": 0,
            "indent": 0
        },
        "numberFormat": "General",
        "protection": {
            "locked": true,
            "hidden": false
        }
    }
    """

    __tablename__ = "cell_formats"

    # SHA-256 hash as primary key (content-addressable)
    format_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    format_data: Mapped[str] = mapped_column(Text, nullable=False)
    reference_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    # Relationships
    cells: Mapped[list["Cell"]] = relationship("Cell", back_populates="format")
    row_metadata: Mapped[list["RowMetadata"]] = relationship(
        "RowMetadata",
        back_populates="format",
    )
    col_metadata: Mapped[list["ColMetadata"]] = relationship(
        "ColMetadata",
        back_populates="format",
    )

    def __repr__(self) -> str:
        return f"<CellFormat(hash='{self.format_hash[:8]}...')>"
