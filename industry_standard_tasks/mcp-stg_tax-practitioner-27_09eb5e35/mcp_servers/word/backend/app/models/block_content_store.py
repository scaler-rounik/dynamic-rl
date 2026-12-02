"""Block content store for deduplicated content storage."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class BlockContentStore(Base):
    """Centralized content storage with deduplication via content hash."""

    __tablename__ = "block_content_store"

    content_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    reference_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
