"""Cached layout analysis for an uploaded PDF.

PyMuPDF analysis is fast but not free (~50-300ms per page on a typical
laptop), and the layout depends only on the file's bytes — once we've
analyzed a file, the result is good until the bytes change. We cache the
JSON payload keyed on (file_id, content_sha256) so the second open of
a file is effectively free.

The cache row is invalidated lazily: when the layout endpoint runs, it
hashes the current file bytes and bypasses the cache if the stored
``content_sha256`` doesn't match. This keeps the delete-pages flow honest
(it rewrites bytes in place) without requiring a hook.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class PdfLayoutCache(Base):
    __tablename__ = "pdf_layout_cache"

    file_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("uploaded_files.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # Hex sha256 of the file's bytes at the moment we computed the layout.
    # When the file's bytes change (delete-pages, re-upload via convert),
    # this no longer matches and the layout endpoint recomputes.
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=_utcnow,
        onupdate=_utcnow,
        nullable=False,
    )
