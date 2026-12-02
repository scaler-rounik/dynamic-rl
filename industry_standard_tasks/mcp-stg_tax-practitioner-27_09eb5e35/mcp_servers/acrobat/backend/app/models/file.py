"""User-uploaded file metadata."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class UploadedFile(Base):
    """Metadata for a file the user opened from their computer.

    Bytes are stored on disk (under backend/data/uploads/<id>) so the
    SQLite row stays small and we can stream the content back without
    pulling everything into memory.
    """

    __tablename__ = "uploaded_files"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    original_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    # Optional containing folder. NULL means the file lives at the user's
    # documents root. Folder deletion nulls this column rather than removing
    # the file row, so the file resurfaces at root when its folder is gone.
    folder_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("folders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )
    # Set true after the user runs a Compress action on this file. The flag is
    # checked by /files/{id}/compress so subsequent runs are a no-op (the size
    # is shrunk only on the first compress to honor the "one time only"
    # requirement).
    compressed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Soft-delete marker. NULL = active row; non-null = the user deleted the
    # file from Your Documents. Soft delete keeps the bytes on disk and the
    # metadata row intact so seeded files can be restored (re-running the
    # seed flips this back to NULL). All read endpoints filter on this
    # column so deleted files don't leak into lists, viewer fetches, etc.
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=False), nullable=True
    )
