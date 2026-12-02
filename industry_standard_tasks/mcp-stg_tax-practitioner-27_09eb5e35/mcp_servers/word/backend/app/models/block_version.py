"""Block version model for tracking block changes."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class BlockVersion(Base):
    """Version history for content blocks."""

    __tablename__ = "block_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    block_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("blocks.id", ondelete="CASCADE"), nullable=False
    )
    block_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    block_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    change_type: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )  # create, update, delete
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    block = relationship("Block", back_populates="versions")
