"""WorkbookShare model - user-to-user workbook sharing."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.workbook import Workbook


class WorkbookShare(Base):
    """
    Direct user-to-user workbook sharing.

    Permission levels:
    - view: Read-only access
    - comment: Can view and add comments
    - edit: Full read-write access
    """

    __tablename__ = "workbook_shares"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workbook_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workbooks.id", ondelete="CASCADE"),
        nullable=False,
    )
    shared_with_user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    permission: Mapped[str | None] = mapped_column(String(32), nullable=True)
    shared_by: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    shared_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    # Relationships
    workbook: Mapped["Workbook"] = relationship("Workbook", back_populates="shares")
    shared_with_user: Mapped["User"] = relationship(
        "User",
        foreign_keys=[shared_with_user_id],
    )

    __table_args__ = (
        Index("idx_shares_workbook", "workbook_id"),
        Index("idx_shares_user", "shared_with_user_id"),
        UniqueConstraint("workbook_id", "shared_with_user_id", name="uq_share_workbook_user"),
    )

    def __repr__(self) -> str:
        return f"<WorkbookShare(workbook='{self.workbook_id}', user={self.shared_with_user_id})>"
