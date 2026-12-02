"""ConditionalFormattingRule model - conditional formatting rules per sheet."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.sheet import Sheet


class ConditionalFormattingRule(Base):
    """
    Stores conditional formatting rules for a sheet.

    Rules are evaluated client-side in priority order.
    format_style uses the same keys as the frontend Cell interface
    (bg, fc, bl, it, ul, cl) for direct overlay during canvas rendering.

    Rule types:
    - "cellIs": Highlight Cell Rules (greaterThan, lessThan, between, equalTo,
                textContains, duplicateValues, dateOccurring)
    - "top10": Top/Bottom Rules (future)
    - "dataBar": Data Bars (future)
    - "colorScale": Color Scales (future)
    - "iconSet": Icon Sets (future)
    - "formula": Custom formula (future)

    values JSON examples:
    - greaterThan: ["100"]
    - between: ["10", "50"]
    - textContains: ["error"]
    - dateOccurring: ["today"]
    - duplicateValues: ["duplicate"] or ["unique"]

    format_style JSON example:
    {"bg": "#FFC7CE", "fc": "#9C0006", "bl": true}
    """

    __tablename__ = "conditional_formatting_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sheet_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("sheets.id", ondelete="CASCADE"),
        nullable=False,
    )
    rule_type: Mapped[str] = mapped_column(String(32), nullable=False)
    operator: Mapped[str | None] = mapped_column(String(32), nullable=True)
    values: Mapped[str | None] = mapped_column(Text, nullable=True)
    ranges: Mapped[str] = mapped_column(Text, nullable=False)
    format_style: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    stop_if_true: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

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
    sheet: Mapped["Sheet"] = relationship("Sheet", back_populates="conditional_formatting_rules")

    __table_args__ = (
        Index("idx_cf_sheet", "sheet_id"),
        Index("idx_cf_priority", "sheet_id", "priority"),
    )

    def __repr__(self) -> str:
        return (
            f"<ConditionalFormattingRule(id={self.id}, "
            f"type='{self.rule_type}', op='{self.operator}')>"
        )
