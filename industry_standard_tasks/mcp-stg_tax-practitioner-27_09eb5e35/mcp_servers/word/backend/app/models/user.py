"""User model for authentication and user management."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class User(Base):
    """User account for document management."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    documents = relationship(
        "Document",
        back_populates="owner",
        foreign_keys="Document.owner_id",
        cascade="all, delete-orphan",
    )
    documents_deleted = relationship(
        "Document", foreign_keys="Document.deleted_by", overlaps="deleted_by_user"
    )
    folders = relationship(
        "Folder",
        back_populates="owner",
        foreign_keys="Folder.owner_id",
        cascade="all, delete-orphan",
    )
    comments = relationship("Comment", back_populates="user", cascade="all, delete-orphan")
    shared_documents = relationship(
        "DocumentShare",
        back_populates="shared_with_user",
        foreign_keys="DocumentShare.shared_with_user_id",
        cascade="all, delete-orphan",
    )
    documents_shared_by_me = relationship(
        "DocumentShare", foreign_keys="DocumentShare.shared_by", overlaps="shared_by_user"
    )
    document_preferences = relationship(
        "UserDocumentPreference", back_populates="user", cascade="all, delete-orphan"
    )
