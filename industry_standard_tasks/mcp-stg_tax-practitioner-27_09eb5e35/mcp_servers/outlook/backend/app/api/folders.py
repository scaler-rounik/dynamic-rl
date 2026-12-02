"""Folders API endpoints."""

import re

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.models.folder import Folder
from app.models.message import Message

router = APIRouter(prefix="/folders", tags=["folders"])


class FolderResponse(BaseModel):
    """Schema for folder response."""

    id: int
    name: str
    slug: str
    folder_type: str
    icon: str | None
    color: str | None = None
    is_favorite: bool
    unread_count: int
    total_count: int
    sort_order: int
    parent_id: int | None = None

    class Config:
        from_attributes = True


class FoldersListResponse(BaseModel):
    """Schema for folders list response."""

    folders: list[FolderResponse]


class FolderCreate(BaseModel):
    """Schema for creating a new folder."""

    name: str = Field(..., min_length=1, max_length=255)
    parent_id: int | None = None


class FolderUpdate(BaseModel):
    """Schema for updating an existing folder."""

    name: str | None = Field(None, min_length=1, max_length=255)
    color: str | None = Field(None, max_length=50)
    parent_id: int | None = None


@router.get("", response_model=FoldersListResponse)
def get_folders(
    db: Session = Depends(get_db),
) -> FoldersListResponse:
    """Get all folders with their counts calculated dynamically from messages."""
    folders = db.query(Folder).order_by(Folder.sort_order).all()

    # Calculate counts for each folder dynamically
    folder_items = []
    for folder in folders:
        # Calculate total_count from actual messages
        total_count = db.query(func.count(Message.id)).filter(
            Message.folder_id == folder.id
        ).scalar() or 0

        # Calculate unread_count from actual unread messages
        unread_count = db.query(func.count(Message.id)).filter(
            Message.folder_id == folder.id,
            Message.is_read == False
        ).scalar() or 0

        folder_items.append(
            FolderResponse(
                id=folder.id,
                name=folder.name,
                slug=folder.slug,
                folder_type=folder.folder_type,
                icon=folder.icon,
                color=folder.color,
                is_favorite=folder.is_favorite,
                unread_count=unread_count,
                total_count=total_count,
                sort_order=folder.sort_order,
                parent_id=folder.parent_id,
            )
        )

    return FoldersListResponse(folders=folder_items)


class MarkAllReadResponse(BaseModel):
    """Response for mark all as read endpoint."""

    marked_count: int
    folder_id: int


class EmptyFolderResponse(BaseModel):
    """Response for emptying a folder."""

    folder_id: int
    # Number of messages that were processed (moved to Trash or permanently
    # deleted, depending on whether the folder being emptied is Trash itself).
    affected_count: int
    # IDs of every message that was processed. The frontend uses this to
    # close any currently-open email tab whose message just got moved or
    # deleted, so the reading pane doesn't keep showing a now-relocated mail.
    affected_message_ids: list[int]
    permanently_deleted: bool


@router.post("/{folder_id}/empty", response_model=EmptyFolderResponse)
def empty_folder(
    folder_id: int,
    db: Session = Depends(get_db),
) -> EmptyFolderResponse:
    """Empty a folder.

    For Trash itself, all messages are permanently deleted (and cascades
    clean up attachments / recipients / categories). For any other folder,
    every message in it is moved to the Trash folder, mirroring Outlook's
    behavior — the folder structure itself is not touched.
    """
    folder = db.query(Folder).filter(Folder.id == folder_id).first()
    if not folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Folder not found",
        )

    is_trash = folder.slug == "trash"

    # Collect IDs first so we can return them regardless of which branch
    # below runs — the update/delete query itself doesn't expose them.
    affected_ids: list[int] = [
        row[0]
        for row in db.query(Message.id).filter(Message.folder_id == folder_id).all()
    ]

    if is_trash:
        # Permanent delete. Message FKs declare cascade delete-orphan to
        # MessageRecipient / Attachment / MessageCategory and `ondelete`
        # cascades at the DB layer, so dependent rows go with the messages.
        db.query(Message).filter(
            Message.folder_id == folder_id
        ).delete(synchronize_session=False)
    else:
        trash_folder = db.query(Folder).filter(Folder.slug == "trash").first()
        if not trash_folder:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Trash folder not found",
            )
        db.query(Message).filter(
            Message.folder_id == folder_id
        ).update({"folder_id": trash_folder.id}, synchronize_session=False)

    db.commit()

    return EmptyFolderResponse(
        folder_id=folder_id,
        affected_count=len(affected_ids),
        affected_message_ids=affected_ids,
        permanently_deleted=is_trash,
    )


@router.patch("/{folder_id}/mark-all-read", response_model=MarkAllReadResponse)
def mark_all_as_read(
    folder_id: int,
    db: Session = Depends(get_db),
) -> MarkAllReadResponse:
    """Mark all unread messages in a folder as read."""
    # Update all unread messages in this folder to read
    updated_count = db.query(Message).filter(
        Message.folder_id == folder_id,
        Message.is_read == False
    ).update({"is_read": True})
    
    db.commit()
    
    return MarkAllReadResponse(
        marked_count=updated_count,
        folder_id=folder_id,
    )


@router.patch("/{folder_id}/toggle-favorite", response_model=FolderResponse)
def toggle_favorite(
    folder_id: int,
    db: Session = Depends(get_db),
) -> FolderResponse:
    """Toggle the favorite status of a folder."""
    folder = db.query(Folder).filter(Folder.id == folder_id).first()
    
    if not folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Folder not found",
        )
    
    # Toggle the favorite status
    folder.is_favorite = not folder.is_favorite
    db.commit()
    db.refresh(folder)
    
    # Calculate counts for the response
    total_count = db.query(func.count(Message.id)).filter(
        Message.folder_id == folder.id
    ).scalar() or 0
    
    unread_count = db.query(func.count(Message.id)).filter(
        Message.folder_id == folder.id,
        Message.is_read == False
    ).scalar() or 0
    
    return FolderResponse(
        id=folder.id,
        name=folder.name,
        slug=folder.slug,
        folder_type=folder.folder_type,
        icon=folder.icon,
        color=folder.color,
        is_favorite=folder.is_favorite,
        unread_count=unread_count,
        total_count=total_count,
        sort_order=folder.sort_order,
        parent_id=folder.parent_id,
    )


@router.patch("/{folder_id}", response_model=FolderResponse)
def update_folder(
    folder_id: int,
    update: FolderUpdate,
    db: Session = Depends(get_db),
) -> FolderResponse:
    """Update a folder's name and/or color. System folders cannot be renamed."""
    folder = db.query(Folder).filter(Folder.id == folder_id).first()

    if not folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Folder not found",
        )

    if update.name is not None:
        # Only top-level system folders (Inbox, Sent, Archive, …) are
        # protected. A row that's nested under a system folder is an
        # organisational subfolder regardless of its `folder_type`, so users
        # are free to rename it.
        if folder.folder_type == "system" and folder.parent_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot rename system folders",
            )
        folder.name = update.name

    # Color update is allowed on any folder (including system folders).
    # `color` in the payload uses an explicit sentinel "" to clear; otherwise sets the value.
    if "color" in update.model_fields_set:
        folder.color = update.color or None

    # Parent change (Move) — top-level system folders can never be moved.
    # Nested folders (anything with parent_id set) are user-organised content
    # and may be moved freely, even if their seeded folder_type is 'system'.
    if "parent_id" in update.model_fields_set:
        if folder.folder_type == "system" and folder.parent_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot move system folders",
            )
        new_parent_id = update.parent_id
        # A seeded system-type subfolder may move between folders, but must
        # never become a top-level row — it would re-lock itself (rename/move/
        # delete guards key off system + parent_id is None) and vanish from the
        # sidebar (only the 7 known system slugs render at the root).
        if folder.folder_type == "system" and new_parent_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot move system folders to the top level",
            )
        if new_parent_id is not None:
            if new_parent_id == folder.id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot move folder into itself",
                )
            parent = db.query(Folder).filter(Folder.id == new_parent_id).first()
            if not parent:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Destination folder not found",
                )
            # Walk up the destination's ancestors — if we encounter `folder`,
            # the move would create a cycle.
            ancestor = parent
            while ancestor is not None:
                if ancestor.id == folder.id:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Cannot move folder into one of its descendants",
                    )
                ancestor = (
                    db.query(Folder).filter(Folder.id == ancestor.parent_id).first()
                    if ancestor.parent_id is not None else None
                )
        folder.parent_id = new_parent_id

    db.commit()
    db.refresh(folder)

    total_count = db.query(func.count(Message.id)).filter(
        Message.folder_id == folder.id
    ).scalar() or 0
    unread_count = db.query(func.count(Message.id)).filter(
        Message.folder_id == folder.id,
        Message.is_read == False
    ).scalar() or 0

    return FolderResponse(
        id=folder.id,
        name=folder.name,
        slug=folder.slug,
        folder_type=folder.folder_type,
        icon=folder.icon,
        color=folder.color,
        is_favorite=folder.is_favorite,
        unread_count=unread_count,
        total_count=total_count,
        sort_order=folder.sort_order,
        parent_id=folder.parent_id,
    )


def generate_slug(name: str) -> str:
    """Generate a URL-friendly slug from folder name."""
    slug = name.lower().strip()
    slug = re.sub(r"[^a-z0-9\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug)
    slug = slug.strip("-")
    return slug or "folder"


@router.post("", response_model=FolderResponse, status_code=status.HTTP_201_CREATED)
def create_folder(
    folder_data: FolderCreate,
    db: Session = Depends(get_db),
) -> FolderResponse:
    """Create a new user folder."""
    user_id = get_current_user_id(db)

    # If parent_id is provided, verify the parent folder exists
    if folder_data.parent_id:
        parent_folder = db.query(Folder).filter(Folder.id == folder_data.parent_id).first()
        if not parent_folder:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Parent folder not found",
            )

    # Generate a unique slug
    base_slug = generate_slug(folder_data.name)
    slug = base_slug
    counter = 1
    while db.query(Folder).filter(Folder.slug == slug).first():
        slug = f"{base_slug}-{counter}"
        counter += 1

    # Get the max sort_order for positioning
    max_sort_order = db.query(func.max(Folder.sort_order)).scalar() or 0

    # Create the folder
    new_folder = Folder(
        user_id=user_id,
        parent_id=folder_data.parent_id,
        name=folder_data.name,
        slug=slug,
        folder_type="user",
        is_favorite=False,
        is_visible=True,
        unread_count=0,
        total_count=0,
        sort_order=max_sort_order + 1,
    )

    db.add(new_folder)
    db.commit()
    db.refresh(new_folder)

    return FolderResponse(
        id=new_folder.id,
        name=new_folder.name,
        slug=new_folder.slug,
        folder_type=new_folder.folder_type,
        icon=new_folder.icon,
        color=new_folder.color,
        is_favorite=new_folder.is_favorite,
        unread_count=0,
        total_count=0,
        sort_order=new_folder.sort_order,
        parent_id=new_folder.parent_id,
    )


class FolderDeleteResponse(BaseModel):
    """Response for folder deletion."""

    deleted_folder_id: int
    messages_moved_to_trash: int


@router.delete("/{folder_id}", response_model=FolderDeleteResponse)
def delete_folder(
    folder_id: int,
    db: Session = Depends(get_db),
) -> FolderDeleteResponse:
    """Delete a user folder. Messages are moved to Trash."""
    folder = db.query(Folder).filter(Folder.id == folder_id).first()

    if not folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Folder not found",
        )

    # Only top-level system folders (Inbox, Sent, Archive, …) are protected.
    # Nested rows — including legacy seeded entries like Archive/2024 that
    # carry folder_type='system' — are organisational subfolders and may be
    # deleted along with their children.
    if folder.folder_type == "system" and folder.parent_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete system folders",
        )

    # Find the Trash folder to move messages to
    trash_folder = db.query(Folder).filter(Folder.slug == "trash").first()
    if not trash_folder:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Trash folder not found",
        )

    # Recursively collect all folder IDs to delete (including subfolders)
    def get_all_subfolder_ids(parent_id: int) -> list[int]:
        subfolder_ids = []
        subfolders = db.query(Folder).filter(Folder.parent_id == parent_id).all()
        for subfolder in subfolders:
            subfolder_ids.append(subfolder.id)
            subfolder_ids.extend(get_all_subfolder_ids(subfolder.id))
        return subfolder_ids

    folder_ids_to_delete = [folder_id] + get_all_subfolder_ids(folder_id)

    # Move all messages from these folders to Trash
    messages_moved = db.query(Message).filter(
        Message.folder_id.in_(folder_ids_to_delete)
    ).update({"folder_id": trash_folder.id}, synchronize_session=False)

    # Delete all folders (subfolders first due to foreign key constraints)
    for fid in reversed(folder_ids_to_delete):
        db.query(Folder).filter(Folder.id == fid).delete()

    db.commit()

    return FolderDeleteResponse(
        deleted_folder_id=folder_id,
        messages_moved_to_trash=messages_moved,
    )
