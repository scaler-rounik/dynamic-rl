"""Per-file PDF text annotations (highlight / underline / strikethrough).

Mirrors the pdf_edit storage shape: one row per file, full payload as a
JSON blob. Reads hydrate the entire array on the frontend; writes are
debounced and PUT the whole list back atomically.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class PdfAnnotation(Base):
    __tablename__ = "pdf_annotations"

    file_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("uploaded_files.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # JSON-encoded array of Annotation objects. SQLite's JSON1 is not enabled
    # in our build and we never query inside the blob, so plain TEXT is fine.
    payload: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=_utcnow,
        onupdate=_utcnow,
        nullable=False,
    )
