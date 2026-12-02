"""Workbook API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.config import get_settings
from app.schemas.sheet import SheetResponse
from app.schemas.workbook import (
    WorkbookCreate,
    WorkbookListResponse,
    WorkbookResponse,
    WorkbookUpdate,
    WorkbookWithSheetsResponse,
)
from app.services import workbook_service

router = APIRouter(prefix="/workbooks", tags=["Workbooks"])
settings = get_settings()


@router.get("", response_model=WorkbookListResponse)
def list_workbooks(
    owner_id: int | None = None,
    folder_id: int | None = None,
    include_shared: bool = False,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> WorkbookListResponse:
    """List workbooks with optional filters (``include_shared``: plus those shared with ``owner_id``)."""
    workbooks, total = workbook_service.get_workbooks(
        db,
        owner_id=owner_id,
        folder_id=folder_id,
        skip=skip,
        limit=limit,
        include_shared=include_shared,
    )
    return WorkbookListResponse(
        workbooks=[WorkbookResponse.model_validate(w) for w in workbooks],
        total=total,
        has_more=skip + len(workbooks) < total,
    )


@router.get("/shared/{user_id}", response_model=WorkbookListResponse)
def list_shared_workbooks(
    user_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> WorkbookListResponse:
    """List workbooks shared with a user."""
    workbooks, total = workbook_service.get_shared_workbooks(db, user_id, skip=skip, limit=limit)
    return WorkbookListResponse(
        workbooks=[WorkbookResponse.model_validate(w) for w in workbooks],
        total=total,
        has_more=skip + len(workbooks) < total,
    )


@router.get("/{workbook_id}", response_model=WorkbookResponse)
def get_workbook(
    workbook_id: str,
    db: Session = Depends(get_db),
) -> WorkbookResponse:
    """Get a workbook by ID."""
    workbook = workbook_service.get_workbook(db, workbook_id)
    if not workbook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workbook {workbook_id} not found",
        )
    return WorkbookResponse.model_validate(workbook)


@router.get("/{workbook_id}/full", response_model=WorkbookWithSheetsResponse)
def get_workbook_full(
    workbook_id: str,
    db: Session = Depends(get_db),
) -> WorkbookWithSheetsResponse:
    """Get a workbook with all sheets."""
    workbook = workbook_service.get_workbook_with_sheets(db, workbook_id)
    if not workbook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workbook {workbook_id} not found",
        )
    return WorkbookWithSheetsResponse(
        id=workbook.id,
        title=workbook.title,
        owner_id=workbook.owner_id,
        folder_id=workbook.folder_id,
        active_sheet_id=workbook.active_sheet_id,
        metadata_json=workbook.metadata_json,
        is_deleted=workbook.is_deleted,
        created_at=workbook.created_at,
        updated_at=workbook.updated_at,
        last_accessed_at=workbook.last_accessed_at,
        sheets=[SheetResponse.model_validate(s) for s in workbook.sheets if not s.is_deleted],
    )


@router.post("", response_model=WorkbookResponse, status_code=status.HTTP_201_CREATED)
def create_workbook(
    workbook_data: WorkbookCreate,
    db: Session = Depends(get_db),
) -> WorkbookResponse:
    """Create a new workbook."""
    workbook = workbook_service.create_workbook(db, workbook_data)
    return WorkbookResponse.model_validate(workbook)


@router.patch("/{workbook_id}", response_model=WorkbookResponse)
def update_workbook(
    workbook_id: str,
    workbook_data: WorkbookUpdate,
    db: Session = Depends(get_db),
) -> WorkbookResponse:
    """Update a workbook."""
    workbook = workbook_service.update_workbook(db, workbook_id, workbook_data)
    if not workbook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workbook {workbook_id} not found",
        )
    return WorkbookResponse.model_validate(workbook)


@router.post("/{workbook_id}/access", response_model=WorkbookResponse)
def update_last_accessed(
    workbook_id: str,
    db: Session = Depends(get_db),
) -> WorkbookResponse:
    """Update the last accessed timestamp."""
    workbook = workbook_service.update_last_accessed(db, workbook_id)
    if not workbook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workbook {workbook_id} not found",
        )
    return WorkbookResponse.model_validate(workbook)


@router.post("/{workbook_id}/delete", response_model=WorkbookResponse)
def soft_delete_workbook(
    workbook_id: str,
    deleted_by: int | None = None,
    db: Session = Depends(get_db),
) -> WorkbookResponse:
    """Soft delete a workbook."""
    workbook = workbook_service.soft_delete_workbook(db, workbook_id, deleted_by)
    if not workbook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workbook {workbook_id} not found",
        )
    return WorkbookResponse.model_validate(workbook)


@router.post("/{workbook_id}/restore", response_model=WorkbookResponse)
def restore_workbook(
    workbook_id: str,
    db: Session = Depends(get_db),
) -> WorkbookResponse:
    """Restore a soft-deleted workbook."""
    workbook = workbook_service.restore_workbook(db, workbook_id)
    if not workbook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Deleted workbook {workbook_id} not found",
        )
    return WorkbookResponse.model_validate(workbook)


@router.delete("/{workbook_id}", status_code=status.HTTP_204_NO_CONTENT)
def hard_delete_workbook(
    workbook_id: str,
    db: Session = Depends(get_db),
) -> None:
    """Permanently delete a workbook."""
    success = workbook_service.hard_delete_workbook(db, workbook_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workbook {workbook_id} not found",
        )


@router.post("/{workbook_id}/duplicate", response_model=WorkbookResponse)
def duplicate_workbook(
    workbook_id: str,
    new_owner_id: int | None = None,
    new_title: str | None = None,
    db: Session = Depends(get_db),
) -> WorkbookResponse:
    """Duplicate a workbook with all sheets and cells."""
    workbook = workbook_service.duplicate_workbook(db, workbook_id, new_owner_id, new_title)
    if not workbook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workbook {workbook_id} not found",
        )
    return WorkbookResponse.model_validate(workbook)
