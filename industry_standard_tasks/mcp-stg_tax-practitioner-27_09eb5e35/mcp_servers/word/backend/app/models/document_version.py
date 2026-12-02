"""Document version model for document history tracking."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class DocumentVersion(Base):
    """Snapshot of a document at a specific point in time."""

    __tablename__ = "document_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_auto_save: Mapped[bool | None] = mapped_column(Boolean, default=False, nullable=True)
    metadata_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON string

    # Relationships
    document = relationship("Document", back_populates="versions")
