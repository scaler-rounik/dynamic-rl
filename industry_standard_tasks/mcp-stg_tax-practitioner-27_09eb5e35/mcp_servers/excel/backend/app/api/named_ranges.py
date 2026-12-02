"""NamedRange API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.named_range import (
    NamedRangeCreate,
    NamedRangeListResponse,
    NamedRangeResponse,
    NamedRangeUpdate,
)
from app.services import named_range_service

router = APIRouter(prefix="/named-ranges", tags=["Named Ranges"])


@router.get("/workbook/{workbook_id}", response_model=NamedRangeListResponse)
def list_named_ranges(
    workbook_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> NamedRangeListResponse:
    """Get all named ranges for a workbook."""
    named_ranges, total = named_range_service.get_named_ranges_by_workbook(
        db,
        workbook_id,
        skip=skip,
        limit=limit,
    )
    return NamedRangeListResponse(
        named_ranges=[NamedRangeResponse.model_validate(nr) for nr in named_ranges],
        total=total,
    )


@router.get("/{named_range_id}", response_model=NamedRangeResponse)
def get_named_range(
    named_range_id: int,
    db: Session = Depends(get_db),
) -> NamedRangeResponse:
    """Get a named range by ID."""
    named_range = named_range_service.get_named_range(db, named_range_id)
    if not named_range:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Named range {named_range_id} not found",
        )
    return NamedRangeResponse.model_validate(named_range)


@router.post("", response_model=NamedRangeResponse, status_code=status.HTTP_201_CREATED)
def create_named_range(
    data: NamedRangeCreate,
    db: Session = Depends(get_db),
) -> NamedRangeResponse:
    """Create a named range."""
    # Check for duplicates
    existing = named_range_service.get_named_range_by_name(
        db,
        data.workbook_id,
        data.name,
        data.sheet_id,
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Named range '{data.name}' already exists in this scope",
        )
    named_range = named_range_service.create_named_range(db, data)
    return NamedRangeResponse.model_validate(named_range)


@router.patch("/{named_range_id}", response_model=NamedRangeResponse)
def update_named_range(
    named_range_id: int,
    data: NamedRangeUpdate,
    db: Session = Depends(get_db),
) -> NamedRangeResponse:
    """Update a named range."""
    named_range = named_range_service.update_named_range(db, named_range_id, data)
    if not named_range:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Named range {named_range_id} not found",
        )
    return NamedRangeResponse.model_validate(named_range)


@router.delete("/{named_range_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_named_range(
    named_range_id: int,
    db: Session = Depends(get_db),
) -> None:
    """Delete a named range."""
    success = named_range_service.delete_named_range(db, named_range_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Named range {named_range_id} not found",
        )
