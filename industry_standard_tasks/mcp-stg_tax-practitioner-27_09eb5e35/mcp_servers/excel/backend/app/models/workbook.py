"""Workbook model - main container like an Excel file."""

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.comment import Comment
    from app.models.folder import Folder
    from app.models.named_range import NamedRange
    from app.models.note import Note
    from app.models.sheet import Sheet
    from app.models.user import User
    from app.models.workbook_link import WorkbookLink
    from app.models.workbook_share import WorkbookShare
    from app.models.workbook_version import WorkbookVersion


def generate_uuid() -> str:
    """Generate a UUID v4 string for workbook ID."""
    return str(uuid.uuid4())


class Workbook(Base):
    """Main container equivalent to an Excel .xlsx file."""

    __tablename__ = "workbooks"

    # Use UUID for public entities (per backend_rules.md)
    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=generate_uuid,
    )
    title: Mapped[str | None] = mapped_column(
        String(512),
        nullable=True,
        default="Untitled Spreadsheet",
    )
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    folder_id: Mapped[int | None] = mapped_column(
        ForeignKey("folders.id", ondelete="SET NULL"),
        nullable=True,
    )
    active_sheet_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    metadata_json: Mapped[str | None] = mapped_column(
        "metadata",
        Text,
        nullable=True,
    )

    # Soft delete
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    deleted_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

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
    last_accessed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Relationships
    owner: Mapped["User"] = relationship(
        "User",
        back_populates="workbooks",
        foreign_keys=[owner_id],
    )
    folder: Mapped["Folder | None"] = relationship(
        "Folder",
        back_populates="workbooks",
    )
    sheets: Mapped[list["Sheet"]] = relationship(
        "Sheet",
        back_populates="workbook",
        cascade="all, delete-orphan",
        order_by="Sheet.sheet_index",
    )
    versions: Mapped[list["WorkbookVersion"]] = relationship(
        "WorkbookVersion",
        back_populates="workbook",
        cascade="all, delete-orphan",
    )
    shares: Mapped[list["WorkbookShare"]] = relationship(
        "WorkbookShare",
        back_populates="workbook",
        cascade="all, delete-orphan",
    )
    links: Mapped[list["WorkbookLink"]] = relationship(
        "WorkbookLink",
        back_populates="workbook",
        cascade="all, delete-orphan",
    )
    named_ranges: Mapped[list["NamedRange"]] = relationship(
        "NamedRange",
        back_populates="workbook",
        cascade="all, delete-orphan",
    )
    comments: Mapped[list["Comment"]] = relationship(
        "Comment",
        back_populates="workbook",
        cascade="all, delete-orphan",
    )
    notes: Mapped[list["Note"]] = relationship(
        "Note",
        back_populates="workbook",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("idx_workbooks_owner", "owner_id"),
        Index("idx_workbooks_folder", "folder_id"),
        Index("idx_workbooks_owner_deleted", "owner_id", "is_deleted"),
    )

    @property
    def folder_name(self) -> str | None:
        """Name of the containing folder, or None for the root ("My Files")."""
        if self.folder_id is None or self.folder is None or self.folder.is_deleted:
            return None
        return self.folder.name

    @property
    def owner_name(self) -> str | None:
        """Display name of the owner (load `owner` with selectinload in list queries)."""
        return self.owner.name if self.owner is not None else None

    def __repr__(self) -> str:
        return f"<Workbook(id='{self.id}', title='{self.title}')>"
