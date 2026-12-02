"""User model for the Excel backend."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.comment import Comment
    from app.models.folder import Folder
    from app.models.note import Note
    from app.models.workbook import Workbook


class User(Base):
    """User accounts for the spreadsheet application."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # Soft delete
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    # Relationships
    workbooks: Mapped[list["Workbook"]] = relationship(
        "Workbook",
        back_populates="owner",
        foreign_keys="Workbook.owner_id",
    )
    folders: Mapped[list["Folder"]] = relationship(
        "Folder",
        back_populates="owner",
    )
    comments: Mapped[list["Comment"]] = relationship(
        "Comment",
        back_populates="user",
    )
    notes: Mapped[list["Note"]] = relationship(
        "Note",
        back_populates="user",
    )

    __table_args__ = (Index("idx_users_email", "email", unique=True),)

    def __repr__(self) -> str:
        return f"<User(id={self.id}, email='{self.email}')>"
