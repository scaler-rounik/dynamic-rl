"""WorkbookLink model - public shareable links."""

import secrets
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.workbook import Workbook


def generate_link_token() -> str:
    """Generate a 32-byte URL-safe secret token."""
    return secrets.token_urlsafe(32)


class WorkbookLink(Base):
    """
    Public shareable links ("Anyone with the link can view/edit").

    Supports expiration and deactivation.
    Tracks access count for analytics.
    """

    __tablename__ = "workbook_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workbook_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workbooks.id", ondelete="CASCADE"),
        nullable=False,
    )
    link_token: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
        default=generate_link_token,
    )
    permission: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    access_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)

    # Timestamp
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    # Relationships
    workbook: Mapped["Workbook"] = relationship("Workbook", back_populates="links")

    __table_args__ = (
        Index("idx_links_token", "link_token", unique=True),
        Index("idx_links_workbook", "workbook_id"),
        Index("idx_links_active", "is_active", "expires_at"),
    )

    @property
    def has_password(self) -> bool:
        """Whether the link has a password set."""
        return self.password_hash is not None

    def __repr__(self) -> str:
        return f"<WorkbookLink(id={self.id}, token='{self.link_token[:8]}...')>"
