"""Folder API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.folder import (
    FolderCreate,
    FolderListResponse,
    FolderResponse,
    FolderUpdate,
    FolderWithContentsResponse,
)
from app.services import folder_service

router = APIRouter(prefix="/folders", tags=["folders"])


@router.get("", response_model=FolderListResponse)
def list_folders(
    owner_id: int | None = Query(None),
    parent_folder_id: int | None = Query(
        None, description="Parent folder ID (null for root folders)"
    ),
    include_deleted: bool = Query(False),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> FolderListResponse:
    """List folders with pagination and optional filtering."""
    folders, total = folder_service.get_folders(
        db,
        owner_id=owner_id,
        parent_folder_id=parent_folder_id,
        skip=skip,
        limit=limit,
        include_deleted=include_deleted,
    )
    return FolderListResponse(
        folders=[FolderResponse.model_validate(folder) for folder in folders], total=total
    )


@router.get("/owner/{owner_id}", response_model=list[FolderResponse])
def list_folders_by_owner(
    owner_id: int,
    include_deleted: bool = Query(False),
    db: Session = Depends(get_db),
) -> list[FolderResponse]:
    """Get all folders for a specific owner (flat list)."""
    folders = folder_service.get_all_folders_by_owner(db, owner_id, include_deleted=include_deleted)
    return [FolderResponse.model_validate(folder) for folder in folders]


@router.get("/{folder_id}", response_model=FolderResponse)
def get_folder(
    folder_id: int,
    db: Session = Depends(get_db),
) -> FolderResponse:
    """Get a folder by ID."""
    folder = folder_service.get_folder_by_id(db, folder_id)
    if not folder:
        raise HTTPException(status_code=404, detail="Folder not found")
    return FolderResponse.model_validate(folder)


@router.get("/{folder_id}/contents", response_model=FolderWithContentsResponse)
def get_folder_contents(
    folder_id: int,
    include_deleted: bool = Query(False),
    db: Session = Depends(get_db),
) -> FolderWithContentsResponse:
    """Get a folder with its subfolders and document count."""
    folder = folder_service.get_folder_by_id(db, folder_id)
    if not folder:
        raise HTTPException(status_code=404, detail="Folder not found")

    subfolders = folder_service.get_subfolders(db, folder_id, include_deleted=include_deleted)
    document_count = folder_service.get_document_count_in_folder(db, folder_id)

    response_dict = FolderResponse.model_validate(folder).model_dump()
    response_dict["subfolders"] = [
        FolderResponse.model_validate(sf).model_dump() for sf in subfolders
    ]
    response_dict["document_count"] = document_count

    return FolderWithContentsResponse(**response_dict)


@router.post("", response_model=FolderResponse, status_code=201)
def create_folder(
    folder_data: FolderCreate,
    db: Session = Depends(get_db),
) -> FolderResponse:
    """Create a new folder."""
    # Validate parent folder exists if specified
    if folder_data.parent_folder_id is not None:
        parent = folder_service.get_folder_by_id(db, folder_data.parent_folder_id)
        if not parent:
            raise HTTPException(status_code=404, detail="Parent folder not found")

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
        raise HTTPException(status_code=404, detail="Folder not found")
    return FolderResponse.model_validate(folder)


@router.post("/{folder_id}/move", response_model=FolderResponse)
def move_folder(
    folder_id: int,
    new_parent_id: int | None = Query(None, description="New parent folder ID (null for root)"),
    db: Session = Depends(get_db),
) -> FolderResponse:
    """Move a folder to a new parent folder."""
    folder = folder_service.move_folder(db, folder_id, new_parent_id)
    if not folder:
        raise HTTPException(
            status_code=400, detail="Cannot move folder (not found or invalid destination)"
        )
    return FolderResponse.model_validate(folder)


@router.post("/{folder_id}/delete", response_model=FolderResponse)
def soft_delete_folder(
    folder_id: int,
    db: Session = Depends(get_db),
) -> FolderResponse:
    """Soft delete a folder."""
    folder = folder_service.soft_delete_folder(db, folder_id)
    if not folder:
        raise HTTPException(status_code=404, detail="Folder not found")
    return FolderResponse.model_validate(folder)


@router.post("/{folder_id}/restore", response_model=FolderResponse)
def restore_folder(
    folder_id: int,
    db: Session = Depends(get_db),
) -> FolderResponse:
    """Restore a soft-deleted folder."""
    folder = folder_service.restore_folder(db, folder_id)
    if not folder:
        raise HTTPException(status_code=404, detail="Folder not found")
    return FolderResponse.model_validate(folder)


@router.delete("/{folder_id}")
def delete_folder(
    folder_id: int,
    db: Session = Depends(get_db),
) -> dict:
    """Permanently delete a folder."""
    success = folder_service.delete_folder(db, folder_id)
    if not success:
        raise HTTPException(status_code=404, detail="Folder not found")
    return {"message": "Folder deleted successfully"}
