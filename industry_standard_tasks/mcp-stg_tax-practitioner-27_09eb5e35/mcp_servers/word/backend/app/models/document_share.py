"""Document sharing model for collaborative access."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class DocumentShare(Base):
    """Sharing permissions for documents."""

    __tablename__ = "document_shares"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    shared_with_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    permission: Mapped[str | None] = mapped_column(String(32), nullable=True)  # view, edit, comment
    shared_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    shared_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    document = relationship("Document", back_populates="shares")
    shared_with_user = relationship(
        "User", back_populates="shared_documents", foreign_keys=[shared_with_user_id]
    )
    shared_by_user = relationship("User", foreign_keys=[shared_by])
