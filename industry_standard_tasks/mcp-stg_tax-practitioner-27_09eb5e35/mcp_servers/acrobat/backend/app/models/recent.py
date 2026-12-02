"""Recent-items feed and curated PDF Spaces shown on the Welcome screen.

These power the Recent table at the bottom of the home page and the
"Get inspired by curated PDF Spaces" carousel above it. They are read-only
denormalized projections — the rows are produced by seeding (curated) or
by the upload/share flows (recent).
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class RecentItem(Base):
    """One row in the Welcome screen's Recent table.

    ``kind`` drives the icon and "PDF SPACE" / "ZIP" / etc. label rendered
    in the NAME column. ``sharing`` is the literal label shown in the
    SHARING column ("Only you", "Shared", etc.).
    """

    __tablename__ = "recent_items"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    sharing: Mapped[str] = mapped_column(String(64), nullable=False, default="Only you")
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=_utcnow, nullable=False
    )
    starred: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    file_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)


class CuratedSpace(Base):
    """A curated PDF Space card in the inspiration carousel."""

    __tablename__ = "curated_spaces"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    cover_image: Mapped[str] = mapped_column(String(512), nullable=False)
    file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
