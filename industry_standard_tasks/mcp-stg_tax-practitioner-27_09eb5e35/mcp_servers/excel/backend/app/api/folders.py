"""Folder API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.folder import (
    FolderCreate,
    FolderListResponse,
    FolderMove,
    FolderResponse,
    FolderUpdate,
    FolderWithContentsResponse,
)
from app.services import folder_service

router = APIRouter(prefix="/folders", tags=["Folders"])


@router.get("", response_model=FolderListResponse)
def list_folders(
    owner_id: int | None = None,
    parent_folder_id: int | None = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> FolderListResponse:
    """List folders with optional filters."""
    folders, total = folder_service.get_folders(
        db,
        owner_id=owner_id,
        parent_folder_id=parent_folder_id,
        skip=skip,
        limit=limit,
    )
    return FolderListResponse(
        folders=[FolderResponse.model_validate(f) for f in folders],
        total=total,
    )


@router.get("/owner/{owner_id}", response_model=FolderListResponse)
def list_folders_by_owner(
    owner_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> FolderListResponse:
    """List all folders for an owner."""
    folders, total = folder_service.get_folders_by_owner(db, owner_id, skip=skip, limit=limit)
    return FolderListResponse(
        folders=[FolderResponse.model_validate(f) for f in folders],
        total=total,
    )


@router.get("/{folder_id}", response_model=FolderResponse)
def get_folder(
    folder_id: int,
    db: Session = Depends(get_db),
) -> FolderResponse:
    """Get a folder by ID."""
    folder = folder_service.get_folder(db, folder_id)
    if not folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Folder {folder_id} not found",
        )
    return FolderResponse.model_validate(folder)


@router.get("/{folder_id}/contents", response_model=FolderWithContentsResponse)
def get_folder_contents(
    folder_id: int,
    db: Session = Depends(get_db),
) -> FolderWithContentsResponse:
    """Get folder with subfolders and workbook count."""
    contents = folder_service.get_folder_contents(db, folder_id)
    if not contents:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Folder {folder_id} not found",
        )
    folder = contents["folder"]
    return FolderWithContentsResponse(
        id=folder.id,
        name=folder.name,
        owner_id=folder.owner_id,
        parent_folder_id=folder.parent_folder_id,
        is_deleted=folder.is_deleted,
        created_at=folder.created_at,
        updated_at=folder.updated_at,
        subfolders=[FolderResponse.model_validate(sf) for sf in contents["subfolders"]],
        workbook_count=contents["workbook_count"],
    )


@router.post("", response_model=FolderResponse, status_code=status.HTTP_201_CREATED)
def create_folder(
    folder_data: FolderCreate,
    db: Session = Depends(get_db),
) -> FolderResponse:
    """Create a new folder."""
    folder = folder_service.create_folder(db, folder_data)
    return FolderResponse.model_validate(folder)


@router.patch("/{folder_id}", response_model=FolderResponse)
def update_folder(
    folder_id: int,
    folder_data: FolderUpdate,
    db: Session = Depends(get_db),
) -> FolderResponse:
    """Update a folder."""
    folder = folder_service.update_folder(db, folder_id, folder_data)
    if not folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Folder {folder_id} not found",
        )
    return FolderResponse.model_validate(folder)


@router.post("/{folder_id}/move", response_model=FolderResponse)
def move_folder(
    folder_id: int,
    move_data: FolderMove,
    db: Session = Depends(get_db),
) -> FolderResponse:
    """Move folder to a new parent."""
    try:
        folder = folder_service.move_folder(db, folder_id, move_data)
        if not folder:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Folder {folder_id} not found",
            )
        return FolderResponse.model_validate(folder)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e


@router.post("/{folder_id}/delete", response_model=FolderResponse)
def soft_delete_folder(
    folder_id: int,
    db: Session = Depends(get_db),
) -> FolderResponse:
    """Soft delete a folder."""
    folder = folder_service.soft_delete_folder(db, folder_id)
    if not folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Folder {folder_id} not found",
        )
    return FolderResponse.model_validate(folder)


@router.post("/{folder_id}/restore", response_model=FolderResponse)
def restore_folder(
    folder_id: int,
    db: Session = Depends(get_db),
) -> FolderResponse:
    """Restore a soft-deleted folder."""
    folder = folder_service.restore_folder(db, folder_id)
    if not folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Deleted folder {folder_id} not found",
        )
    return FolderResponse.model_validate(folder)


@router.delete("/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
def hard_delete_folder(
    folder_id: int,
    db: Session = Depends(get_db),
) -> None:
    """Permanently delete a folder."""
    success = folder_service.hard_delete_folder(db, folder_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Folder {folder_id} not found",
        )
