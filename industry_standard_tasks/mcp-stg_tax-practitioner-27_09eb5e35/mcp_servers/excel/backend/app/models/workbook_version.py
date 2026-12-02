"""WorkbookVersion model - workbook snapshots for version history."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.workbook import Workbook


class WorkbookVersion(Base):
    """
    Major version snapshots of the entire workbook.

    Used for "Version History" feature.
    Can be auto-saved or manually named versions.
    """

    __tablename__ = "workbook_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workbook_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workbooks.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_auto_save: Mapped[bool | None] = mapped_column(Boolean, default=False, nullable=True)
    metadata_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timestamp
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    # Relationships
    workbook: Mapped["Workbook"] = relationship("Workbook", back_populates="versions")

    __table_args__ = (
        Index("idx_workbook_versions_workbook", "workbook_id"),
        Index("idx_workbook_versions_number", "workbook_id", "version_number"),
        Index("idx_workbook_versions_time", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<WorkbookVersion(id={self.id}, workbook='{self.workbook_id}', v={self.version_number})>"
