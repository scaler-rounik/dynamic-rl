"""NamedRange model - named ranges for formulas and navigation."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.sheet import Sheet
    from app.models.workbook import Workbook


class NamedRange(Base):
    """
    Named ranges for formulas and navigation.

    Can be workbook-scoped (sheet_id = null) or sheet-scoped.
    Names must be unique within their scope.
    """

    __tablename__ = "named_ranges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workbook_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workbooks.id", ondelete="CASCADE"),
        nullable=False,
    )
    sheet_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("sheets.id", ondelete="CASCADE"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    range_ref: Mapped[str] = mapped_column(String(255), nullable=False)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    # Relationships
    workbook: Mapped["Workbook"] = relationship("Workbook", back_populates="named_ranges")
    sheet: Mapped["Sheet | None"] = relationship("Sheet", back_populates="named_ranges")

    __table_args__ = (
        Index("idx_named_ranges_workbook", "workbook_id"),
        UniqueConstraint("workbook_id", "sheet_id", "name", name="uq_named_range"),
    )

    def __repr__(self) -> str:
        return f"<NamedRange(name='{self.name}', ref='{self.range_ref}')>"
