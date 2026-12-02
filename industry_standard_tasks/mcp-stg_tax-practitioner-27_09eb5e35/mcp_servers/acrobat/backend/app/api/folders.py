"""Folder hierarchy endpoints for the Documents API."""

from __future__ import annotations

from fastapi import APIRouter, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.schemas.folders import (
    FolderCreate,
    FolderListResponse,
    FolderSchema,
    FolderUpdate,
)
from app.services import folder_service

router = APIRouter(prefix="/folders", tags=["folders"])


@router.get("", response_model=FolderListResponse)
def list_folders(
    parent_id: str | None = Query(
        default=None,
        description=(
            "Limit to direct children of this folder. Omit (or pass empty) "
            "for root-level folders. Use `?all=1` style via the `all` flag "
            "below to fetch every folder regardless of depth."
        ),
    ),
    all_: bool = Query(default=False, alias="all"),
    db: Session = DbSession,
) -> FolderListResponse:
    """Folders owned by the current user.

    Defaults to listing immediate children of ``parent_id``. Pass ``all=1``
    to flatten the whole tree (the FE uses this to build a Move-dialog
    destination list).
    """
    if all_:
        return FolderListResponse(folders=folder_service.list_all_folders(db))
    return FolderListResponse(
        folders=folder_service.list_folders(db, parent_id)
    )


@router.post("", response_model=FolderSchema, status_code=status.HTTP_201_CREATED)
def create_folder(
    payload: FolderCreate, db: Session = DbSession
) -> FolderSchema:
    return folder_service.create_folder(db, payload)


@router.patch("/{folder_id}", response_model=FolderSchema)
def update_folder(
    folder_id: str, payload: FolderUpdate, db: Session = DbSession
) -> FolderSchema:
    """Rename and/or move a folder. Sending an empty body is a no-op."""
    return folder_service.update_folder(db, folder_id, payload)


@router.delete("/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_folder(folder_id: str, db: Session = DbSession) -> Response:
    """Remove a folder. Children cascade; contained files are detached
    (their ``folder_id`` is nulled) so uploads aren't lost."""
    folder_service.delete_folder(db, folder_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
