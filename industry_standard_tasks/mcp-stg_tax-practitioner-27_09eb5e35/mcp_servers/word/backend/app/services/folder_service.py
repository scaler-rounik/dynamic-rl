"""Folder service for managing folder operations."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.folder import Folder
from app.schemas.folder import FolderCreate, FolderUpdate


def get_folder_by_id(db: Session, folder_id: int) -> Optional[Folder]:
    """Get a folder by ID."""
    stmt = select(Folder).where(Folder.id == folder_id)
    result = db.execute(stmt)
    return result.scalar_one_or_none()


def get_folders(
    db: Session,
    owner_id: Optional[int] = None,
    parent_folder_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    include_deleted: bool = False,
) -> tuple[list[Folder], int]:
    """Get folders with pagination and optional filtering."""
    # Build base statement
    stmt = select(Folder)
    count_stmt = select(func.count()).select_from(Folder)

    if not include_deleted:
        stmt = stmt.where(Folder.is_deleted.is_(False))
        count_stmt = count_stmt.where(Folder.is_deleted.is_(False))

    if owner_id is not None:
        stmt = stmt.where(Folder.owner_id == owner_id)
        count_stmt = count_stmt.where(Folder.owner_id == owner_id)

    # Filter by parent folder (None for root folders)
    if parent_folder_id is None:
        stmt = stmt.where(Folder.parent_folder_id.is_(None))
        count_stmt = count_stmt.where(Folder.parent_folder_id.is_(None))
    else:
        stmt = stmt.where(Folder.parent_folder_id == parent_folder_id)
        count_stmt = count_stmt.where(Folder.parent_folder_id == parent_folder_id)

    # Get total count
    total = db.execute(count_stmt).scalar() or 0

    # Get folders with pagination
    stmt = stmt.order_by(Folder.name).offset(skip).limit(limit)
    result = db.execute(stmt)
    folders = list(result.scalars().all())
    return folders, total


def get_all_folders_by_owner(
    db: Session, owner_id: int, include_deleted: bool = False
) -> list[Folder]:
    """Get all folders for an owner (flat list, not paginated)."""
    stmt = select(Folder).where(Folder.owner_id == owner_id)

    if not include_deleted:
        stmt = stmt.where(Folder.is_deleted.is_(False))

    stmt = stmt.order_by(Folder.name)
    result = db.execute(stmt)
    return list(result.scalars().all())


def get_subfolders(db: Session, folder_id: int, include_deleted: bool = False) -> list[Folder]:
    """Get all subfolders of a folder."""
    stmt = select(Folder).where(Folder.parent_folder_id == folder_id)

    if not include_deleted:
        stmt = stmt.where(Folder.is_deleted.is_(False))

    stmt = stmt.order_by(Folder.name)
    result = db.execute(stmt)
    return list(result.scalars().all())


def get_document_count_in_folder(db: Session, folder_id: int) -> int:
    """Get the count of documents in a folder."""
    stmt = (
        select(func.count())
        .select_from(Document)
        .where(Document.folder_id == folder_id, Document.is_deleted.is_(False))
    )
    return db.execute(stmt).scalar() or 0


def create_folder(db: Session, folder_data: FolderCreate) -> Folder:
    """Create a new folder."""
    folder = Folder(**folder_data.model_dump())
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return folder


def update_folder(db: Session, folder_id: int, folder_data: FolderUpdate) -> Optional[Folder]:
    """Update a folder."""
    folder = get_folder_by_id(db, folder_id)
    if not folder:
        return None

    update_dict = folder_data.model_dump(exclude_unset=True)
    for field, value in update_dict.items():
        setattr(folder, field, value)

    db.commit()
    db.refresh(folder)
    return folder


def soft_delete_folder(db: Session, folder_id: int) -> Optional[Folder]:
    """Soft delete a folder."""
    folder = get_folder_by_id(db, folder_id)
    if not folder:
        return None

    folder.is_deleted = True
    folder.deleted_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(folder)
    return folder


def restore_folder(db: Session, folder_id: int) -> Optional[Folder]:
    """Restore a soft-deleted folder."""
    folder = get_folder_by_id(db, folder_id)
    if not folder:
        return None

    folder.is_deleted = False
    folder.deleted_at = None

    db.commit()
    db.refresh(folder)
    return folder


def delete_folder(db: Session, folder_id: int) -> bool:
    """Permanently delete a folder."""
    folder = get_folder_by_id(db, folder_id)
    if not folder:
        return False

    db.delete(folder)
    db.commit()
    return True


def move_folder(db: Session, folder_id: int, new_parent_id: Optional[int]) -> Optional[Folder]:
    """Move a folder to a new parent folder."""
    folder = get_folder_by_id(db, folder_id)
    if not folder:
        return None

    # Prevent moving a folder into itself or its descendants
    if new_parent_id is not None:
        if new_parent_id == folder_id:
            return None  # Cannot move folder into itself

        # Check if new_parent_id is a descendant of folder_id
        current = get_folder_by_id(db, new_parent_id)
        while current:
            if current.parent_folder_id == folder_id:
                return None  # Cannot move folder into its own descendant
            if current.parent_folder_id is None:
                break
            current = get_folder_by_id(db, current.parent_folder_id)

    folder.parent_folder_id = new_parent_id
    db.commit()
    db.refresh(folder)
    return folder
