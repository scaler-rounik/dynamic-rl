"""Per-file edit overrides applied in the viewer's Edit panel.

Each row stores the full edits state for one PDF as a single JSON blob. Reads
hydrate the entire blob into the EditsContext on the frontend; writes
debounce on the client and PUT the whole document back.

Storing one row per file (rather than per-block) keeps save semantics atomic:
either the user's edits state persisted in full, or it didn't. There's also
no query path that needs per-block granularity — we always read all edits
when opening a doc.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class PdfEdit(Base):
    __tablename__ = "pdf_edits"

    file_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("uploaded_files.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # JSON-encoded { [block_id]: BlockEdit }. Stored as TEXT because SQLite
    # JSON1 isn't enabled by default in our build and we never need to query
    # inside the blob.
    payload: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    # Schema version of the payload — bumped when BlockEdit's shape changes
    # incompatibly so a migration step can rewrite stored rows.
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=_utcnow,
        onupdate=_utcnow,
        nullable=False,
    )
