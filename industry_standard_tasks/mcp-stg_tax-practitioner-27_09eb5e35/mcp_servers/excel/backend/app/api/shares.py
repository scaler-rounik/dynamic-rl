"""Share API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.share import (
    WorkbookShareCreate,
    WorkbookShareListResponse,
    WorkbookShareResponse,
    WorkbookShareUpdate,
)
from app.services import share_service

router = APIRouter(prefix="/shares", tags=["Shares"])


@router.get("/workbook/{workbook_id}", response_model=WorkbookShareListResponse)
def list_shares_by_workbook(
    workbook_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> WorkbookShareListResponse:
    """Get all shares for a workbook."""
    shares, total = share_service.get_shares_by_workbook(db, workbook_id, skip=skip, limit=limit)
    return WorkbookShareListResponse(
        shares=[WorkbookShareResponse.model_validate(s) for s in shares],
        total=total,
    )


@router.get("/user/{user_id}", response_model=WorkbookShareListResponse)
def list_shares_by_user(
    user_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> WorkbookShareListResponse:
    """Get all shares for a user."""
    shares, total = share_service.get_shares_by_user(db, user_id, skip=skip, limit=limit)
    return WorkbookShareListResponse(
        shares=[WorkbookShareResponse.model_validate(s) for s in shares],
        total=total,
    )


@router.post("", response_model=WorkbookShareResponse, status_code=status.HTTP_201_CREATED)
def create_share(
    share_data: WorkbookShareCreate,
    db: Session = Depends(get_db),
) -> WorkbookShareResponse:
    """Share a workbook with a user."""
    share = share_service.create_share(db, share_data)
    return WorkbookShareResponse.model_validate(share)


@router.patch("/{share_id}", response_model=WorkbookShareResponse)
def update_share(
    share_id: int,
    data: WorkbookShareUpdate,
    db: Session = Depends(get_db),
) -> WorkbookShareResponse:
    """Update a share's permission."""
    share = share_service.update_share(db, share_id, data)
    if not share:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Share {share_id} not found",
        )
    return WorkbookShareResponse.model_validate(share)


@router.delete("/{share_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_share(
    share_id: int,
    db: Session = Depends(get_db),
) -> None:
    """Revoke a share."""
    success = share_service.delete_share(db, share_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Share {share_id} not found",
        )
