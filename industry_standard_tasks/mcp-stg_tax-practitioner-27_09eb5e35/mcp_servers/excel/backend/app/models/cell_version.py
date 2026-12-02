"""CellVersion model - cell change history for undo/redo."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.cell import Cell
    from app.models.user import User


class CellVersion(Base):
    """
    Tracks history of cell changes for undo/redo and audit.

    Stores the previous state before each modification.
    Denormalized sheet_id/row/col for efficient history queries.
    """

    __tablename__ = "cell_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cell_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("cells.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Who made the change
    user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Denormalized for efficient queries
    sheet_id: Mapped[str] = mapped_column(String(36), nullable=False)
    row: Mapped[int] = mapped_column(Integer, nullable=False)
    col: Mapped[int] = mapped_column(Integer, nullable=False)

    # Previous state
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    formula: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    change_type: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # New value (for showing old -> new in changes panel)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Batch ID — groups cell versions from a single batch operation (e.g. paste)
    batch_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    # Timestamp
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    # Relationships
    cell: Mapped["Cell | None"] = relationship("Cell", back_populates="versions")
    user: Mapped["User | None"] = relationship("User", lazy="joined")

    __table_args__ = (
        Index("idx_cell_versions_cell", "cell_id"),
        Index("idx_cell_versions_location", "sheet_id", "row", "col"),
        Index("idx_cell_versions_time", "created_at"),
        Index("idx_cell_versions_user", "user_id"),
        Index("idx_cell_versions_batch", "batch_id"),
    )

    def __repr__(self) -> str:
        return f"<CellVersion(id={self.id}, cell={self.cell_id}, type='{self.change_type}')>"
