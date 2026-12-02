"""Folder hierarchy for the Documents API."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Folder(Base):
    """A folder in the user's Documents tree.

    Hierarchy is modeled with a self-referential ``parent_id`` (``None`` =
    root). Removing a parent cascades through children at the ORM layer
    (the `children` relationship's ``cascade="all, delete-orphan"``); files
    inside a deleted folder have their ``folder_id`` nulled by the service
    so they reappear at the user's root rather than vanishing with the dir.
    """

    __tablename__ = "folders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    parent_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("folders.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=_utcnow,
        onupdate=_utcnow,
        nullable=False,
    )

    parent: Mapped["Folder | None"] = relationship(
        "Folder",
        remote_side="Folder.id",
        back_populates="children",
    )
    children: Mapped[list["Folder"]] = relationship(
        "Folder",
        cascade="all, delete-orphan",
        back_populates="parent",
    )
