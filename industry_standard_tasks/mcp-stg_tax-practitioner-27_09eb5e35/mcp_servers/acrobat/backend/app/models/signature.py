"""Saved Fill-and-Sign signatures + initials.

Each row is one entry in a user's signature library. The signature library is
read in the E-Sign side panel as re-usable chips. ``source`` switches the
shape of the row:

- ``"type"``  → ``text`` + ``font_family`` populated; ``image_data`` is null.
- ``"draw"``  → ``image_data`` (PNG data-URL) populated; ``text`` is null.
- ``"image"`` → ``image_data`` (uploaded image data-URL) populated.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Signature(Base):
    __tablename__ = "signatures"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    font_family: Mapped[str | None] = mapped_column(String(64), nullable=True)
    image_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=_utcnow, nullable=False
    )
