"""Sheet API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.sheet import (
    ColMetadataResponse,
    ColMetadataUpdate,
    RowMetadataResponse,
    RowMetadataUpdate,
    SheetCreate,
    SheetListResponse,
    SheetMove,
    SheetResponse,
    SheetUpdate,
)
from app.services import sheet_service

router = APIRouter(prefix="/sheets", tags=["Sheets"])


@router.get("/workbook/{workbook_id}", response_model=SheetListResponse)
def list_sheets(
    workbook_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> SheetListResponse:
    """List all sheets for a workbook."""
    sheets, total = sheet_service.get_sheets_by_workbook(db, workbook_id, skip=skip, limit=limit)
    return SheetListResponse(
        sheets=[SheetResponse.model_validate(s) for s in sheets],
        total=total,
    )


@router.get("/{sheet_id}", response_model=SheetResponse)
def get_sheet(
    sheet_id: str,
    db: Session = Depends(get_db),
) -> SheetResponse:
    """Get a sheet by ID."""
    sheet = sheet_service.get_sheet(db, sheet_id)
    if not sheet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sheet {sheet_id} not found",
        )
    return SheetResponse.model_validate(sheet)


@router.post("", response_model=SheetResponse, status_code=status.HTTP_201_CREATED)
def create_sheet(
    sheet_data: SheetCreate,
    db: Session = Depends(get_db),
) -> SheetResponse:
    """Create a new sheet."""
    sheet = sheet_service.create_sheet(db, sheet_data)
    return SheetResponse.model_validate(sheet)


@router.patch("/{sheet_id}", response_model=SheetResponse)
def update_sheet(
    sheet_id: str,
    sheet_data: SheetUpdate,
    db: Session = Depends(get_db),
) -> SheetResponse:
    """Update a sheet."""
    sheet = sheet_service.update_sheet(db, sheet_id, sheet_data)
    if not sheet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sheet {sheet_id} not found",
        )
    return SheetResponse.model_validate(sheet)


@router.delete("/{sheet_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sheet(
    sheet_id: str,
    db: Session = Depends(get_db),
) -> None:
    """Delete a sheet."""
    success = sheet_service.delete_sheet(db, sheet_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sheet {sheet_id} not found",
        )


@router.post("/{sheet_id}/duplicate", response_model=SheetResponse)
def duplicate_sheet(
    sheet_id: str,
    new_name: str | None = Query(
        default=None, description="Name for the duplicated sheet"
    ),
    target_index: int | None = Query(
        default=None, description="Position to insert the duplicated sheet"
    ),
    db: Session = Depends(get_db),
) -> SheetResponse:
    """Duplicate a sheet."""
    sheet = sheet_service.duplicate_sheet(db, sheet_id, new_name, target_index)
    if not sheet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sheet {sheet_id} not found",
        )
    return SheetResponse.model_validate(sheet)


@router.post("/{sheet_id}/move", response_model=SheetResponse)
def move_sheet(
    sheet_id: str,
    move_data: SheetMove,
    db: Session = Depends(get_db),
) -> SheetResponse:
    """Reorder a sheet."""
    sheet = sheet_service.move_sheet(db, sheet_id, move_data.new_index)
    if not sheet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sheet {sheet_id} not found",
        )
    return SheetResponse.model_validate(sheet)


# Row/Column operations
@router.post("/{sheet_id}/rows/insert", status_code=status.HTTP_200_OK)
def insert_rows(
    sheet_id: str,
    at: int = Query(..., ge=0),
    count: int = Query(1, ge=1),
    db: Session = Depends(get_db),
) -> dict:
    """Insert rows at a position."""
    success = sheet_service.insert_rows(db, sheet_id, at, count)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sheet {sheet_id} not found",
        )
    return {"success": True, "inserted_at": at, "count": count}


@router.delete("/{sheet_id}/rows", status_code=status.HTTP_200_OK)
def delete_rows(
    sheet_id: str,
    start: int = Query(..., ge=0),
    end: int = Query(..., ge=0),
    db: Session = Depends(get_db),
) -> dict:
    """Delete rows in a range."""
    if end < start:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="end must be >= start",
        )
    success = sheet_service.delete_rows(db, sheet_id, start, end)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sheet {sheet_id} not found",
        )
    return {"success": True, "deleted_range": {"start": start, "end": end}}


@router.post("/{sheet_id}/cols/insert", status_code=status.HTTP_200_OK)
def insert_cols(
    sheet_id: str,
    at: int = Query(..., ge=0),
    count: int = Query(1, ge=1),
    db: Session = Depends(get_db),
) -> dict:
    """Insert columns at a position."""
    success = sheet_service.insert_cols(db, sheet_id, at, count)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sheet {sheet_id} not found",
        )
    return {"success": True, "inserted_at": at, "count": count}


@router.delete("/{sheet_id}/cols", status_code=status.HTTP_200_OK)
def delete_cols(
    sheet_id: str,
    start: int = Query(..., ge=0),
    end: int = Query(..., ge=0),
    db: Session = Depends(get_db),
) -> dict:
    """Delete columns in a range."""
    if end < start:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="end must be >= start",
        )
    success = sheet_service.delete_cols(db, sheet_id, start, end)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sheet {sheet_id} not found",
        )
    return {"success": True, "deleted_range": {"start": start, "end": end}}


@router.patch("/{sheet_id}/rows/{row}", response_model=RowMetadataResponse)
def update_row_metadata(
    sheet_id: str,
    row: int,
    data: RowMetadataUpdate,
    db: Session = Depends(get_db),
) -> RowMetadataResponse:
    """Update row metadata (height, hidden)."""
    rm = sheet_service.update_row_metadata(db, sheet_id, row, data)
    if not rm:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sheet {sheet_id} not found",
        )
    return RowMetadataResponse.model_validate(rm)


@router.patch("/{sheet_id}/cols/{col}", response_model=ColMetadataResponse)
def update_col_metadata(
    sheet_id: str,
    col: int,
    data: ColMetadataUpdate,
    db: Session = Depends(get_db),
) -> ColMetadataResponse:
    """Update column metadata (width, hidden)."""
    cm = sheet_service.update_col_metadata(db, sheet_id, col, data)
    if not cm:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sheet {sheet_id} not found",
        )
    return ColMetadataResponse.model_validate(cm)
