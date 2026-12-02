"""Service layer for Folder operations."""

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Folder, Workbook
from app.schemas.folder import FolderCreate, FolderMove, FolderUpdate


def get_folder(db: Session, folder_id: int) -> Folder | None:
    """Get a folder by ID."""
    stmt = select(Folder).where(Folder.id == folder_id, Folder.is_deleted == False)  # noqa: E712
    return db.execute(stmt).scalar_one_or_none()


def get_folders(
    db: Session,
    owner_id: int | None = None,
    parent_folder_id: int | None = None,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[Folder], int]:
    """Get list of folders with optional filters."""
    base_query = select(Folder).where(Folder.is_deleted == False)  # noqa: E712

    if owner_id is not None:
        base_query = base_query.where(Folder.owner_id == owner_id)
    if parent_folder_id is not None:
        base_query = base_query.where(Folder.parent_folder_id == parent_folder_id)

    # Count total
    count_result = list(db.execute(base_query).scalars().all())
    total = len(count_result)

    # Get paginated results
    stmt = base_query.offset(skip).limit(limit).order_by(Folder.name)
    folders = list(db.execute(stmt).scalars().all())

    return folders, total


def get_folders_by_owner(
    db: Session,
    owner_id: int,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[Folder], int]:
    """Get all folders for an owner."""
    return get_folders(db, owner_id=owner_id, skip=skip, limit=limit)


def get_folder_contents(db: Session, folder_id: int) -> dict | None:
    """Get folder with subfolders and workbook count."""
    folder = get_folder(db, folder_id)
    if not folder:
        return None

    # Get subfolders
    subfolder_stmt = select(Folder).where(
        Folder.parent_folder_id == folder_id,
        Folder.is_deleted == False,  # noqa: E712
    )
    subfolders = list(db.execute(subfolder_stmt).scalars().all())

    # Count workbooks
    workbook_count_stmt = select(func.count(Workbook.id)).where(
        Workbook.folder_id == folder_id,
        Workbook.is_deleted == False,  # noqa: E712
    )
    workbook_count = db.execute(workbook_count_stmt).scalar() or 0

    return {
        "folder": folder,
        "subfolders": subfolders,
        "workbook_count": workbook_count,
    }


def create_folder(db: Session, folder_data: FolderCreate) -> Folder:
    """Create a new folder."""
    folder = Folder(
        name=folder_data.name,
        owner_id=folder_data.owner_id,
        parent_folder_id=folder_data.parent_folder_id,
    )
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return folder


def update_folder(db: Session, folder_id: int, folder_data: FolderUpdate) -> Folder | None:
    """Update a folder."""
    folder = get_folder(db, folder_id)
    if not folder:
        return None

    update_data = folder_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(folder, field, value)

    db.commit()
    db.refresh(folder)
    return folder


def move_folder(db: Session, folder_id: int, move_data: FolderMove) -> Folder | None:
    """Move folder to a new parent."""
    folder = get_folder(db, folder_id)
    if not folder:
        return None

    # Prevent moving to self or descendant
    if move_data.parent_folder_id:
        if move_data.parent_folder_id == folder_id:
            raise ValueError("Cannot move folder into itself")
        # Check if new parent is a descendant
        if _is_descendant(db, folder_id, move_data.parent_folder_id):
            raise ValueError("Cannot move folder into its descendant")

    folder.parent_folder_id = move_data.parent_folder_id
    db.commit()
    db.refresh(folder)
    return folder


def _is_descendant(db: Session, folder_id: int, potential_descendant_id: int) -> bool:
    """Check if potential_descendant_id is a descendant of folder_id."""
    current_id: int | None = potential_descendant_id
    while current_id is not None:
        if current_id == folder_id:
            return True
        folder = get_folder(db, current_id)
        if not folder:
            break
        current_id = folder.parent_folder_id
    return False


def soft_delete_folder(db: Session, folder_id: int) -> Folder | None:
    """Soft delete a folder."""
    folder = get_folder(db, folder_id)
    if not folder:
        return None

    folder.is_deleted = True
    folder.deleted_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(folder)
    return folder


def restore_folder(db: Session, folder_id: int) -> Folder | None:
    """Restore a soft-deleted folder."""
    stmt = select(Folder).where(Folder.id == folder_id, Folder.is_deleted == True)  # noqa: E712
    folder = db.execute(stmt).scalar_one_or_none()
    if not folder:
        return None

    folder.is_deleted = False
    folder.deleted_at = None
    db.commit()
    db.refresh(folder)
    return folder


def hard_delete_folder(db: Session, folder_id: int) -> bool:
    """Permanently delete a folder."""
    stmt = select(Folder).where(Folder.id == folder_id)
    folder = db.execute(stmt).scalar_one_or_none()
    if not folder:
        return False

    db.delete(folder)
    db.commit()
    return True
