"""Cell API endpoints."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.config import CURRENT_USER_ID
from app.services import hub_sync
from app.models.sheet import Sheet
from app.schemas.cell import (
    CellBatchRequest,
    CellBatchResponse,
    CellResponse,
    CellUpdate,
    ViewportResponse,
)
from app.schemas.sheet import ColMetadataResponse, RowMetadataResponse
from app.schemas.version import WorkbookVersionCreate
from app.services import cell_service, version_service
from app.utils.cell_utils import parse_cell_ref

router = APIRouter(prefix="/cells", tags=["Cells"])


@router.get("/sheet/{sheet_id}/viewport", response_model=ViewportResponse)
def get_viewport(
    sheet_id: str,
    top: int = Query(0, ge=0),
    left: int = Query(0, ge=0),
    bottom: int = Query(100, ge=0),
    right: int = Query(26, ge=0),
    include_formats: bool = Query(True),
    db: Session = Depends(get_db),
) -> ViewportResponse:
    """Get cells in a viewport range (optimized for rendering)."""
    data = cell_service.get_viewport_data(
        db,
        sheet_id,
        top,
        left,
        bottom,
        right,
        include_formats,
    )

    return ViewportResponse(
        sheet_id=data["sheet_id"],
        cells=[CellResponse.model_validate(c) for c in data["cells"]],
        row_metadata={
            k: RowMetadataResponse.model_validate(v) for k, v in data["row_metadata"].items()
        },
        col_metadata={
            k: ColMetadataResponse.model_validate(v) for k, v in data["col_metadata"].items()
        },
        total_rows=data["total_rows"],
        total_cols=data["total_cols"],
        formats=data["formats"],
    )


@router.get("/sheet/{sheet_id}/range")
def get_range(
    sheet_id: str,
    start: str = Query(..., description="Start cell in A1 notation"),
    end: str = Query(..., description="End cell in A1 notation"),
    db: Session = Depends(get_db),
) -> dict:
    """Get cells in a range (A1 notation)."""
    try:
        start_row, start_col = parse_cell_ref(start)
        end_row, end_col = parse_cell_ref(end)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e

    cells = cell_service.get_cells_in_viewport(
        db,
        sheet_id,
        start_row,
        start_col,
        end_row,
        end_col,
    )
    return {"cells": [CellResponse.model_validate(c) for c in cells]}


@router.get("/{cell_id}", response_model=CellResponse)
def get_cell(
    cell_id: int,
    db: Session = Depends(get_db),
) -> CellResponse:
    """Get a cell by ID."""
    cell = cell_service.get_cell(db, cell_id)
    if not cell:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Cell {cell_id} not found",
        )
    return CellResponse.model_validate(cell)


@router.patch("/{cell_id}", response_model=CellResponse)
def update_cell(
    cell_id: int,
    data: CellUpdate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> CellResponse:
    """Update a cell by ID."""
    cell = cell_service.update_cell(db, cell_id, data)
    if not cell:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Cell {cell_id} not found",
        )
    background_tasks.add_task(
        hub_sync.notify,
        event_type="range_changed",
        entity_id=str(cell_id),
        data={"sheet_id": cell.sheet_id, "row": cell.row, "col": cell.col},
    )
    return CellResponse.model_validate(cell)


@router.post("/batch", response_model=CellBatchResponse)
def batch_update(
    request: CellBatchRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> CellBatchResponse:
    """Execute batch cell operations."""
    # Change tracking is stamped with the acting user (config.yaml login.user_id)
    result = cell_service.batch_update_cells(
        db, request.sheet_id, request.operations, user_id=CURRENT_USER_ID,
    )

    # Auto-create a WorkbookVersion snapshot (activity-based)
    # - If editing continuously (< 2 min gap), update the latest version's
    #   timestamp so the preview grid sees no "future" changes to reverse.
    # - If there's been an idle gap (2+ min), create a new version.
    if result["updated"] > 0 or result["deleted"] > 0:
        sheet: Sheet | None = db.execute(
            select(Sheet).where(Sheet.id == request.sheet_id)
        ).scalar_one_or_none()
        if sheet:
            now: datetime = datetime.now(timezone.utc).replace(tzinfo=None)
            latest = version_service.get_latest_version(db, sheet.workbook_id)
            should_create: bool = True
            if latest and latest.is_auto_save:
                age: timedelta = now - latest.created_at
                if age < timedelta(minutes=2):
                    # Still in same editing session — advance the version
                    # timestamp so that the preview shows the latest state.
                    latest.created_at = now
                    db.commit()
                    should_create = False
                # else: idle gap detected — will create a new version
            if should_create:
                version_service.create_workbook_version(
                    db,
                    WorkbookVersionCreate(
                        workbook_id=sheet.workbook_id,
                        created_by=1,
                        is_auto_save=True,
                    ),
                )

    if result["updated"] > 0 or result["deleted"] > 0:
        background_tasks.add_task(
            hub_sync.notify,
            event_type="range_changed",
            entity_id=request.sheet_id,
            data={"sheet_id": request.sheet_id, "updated": result["updated"], "deleted": result["deleted"]},
        )

    return CellBatchResponse(
        updated=result["updated"],
        deleted=result["deleted"],
        errors=result["errors"],
    )


@router.delete("/sheet/{sheet_id}/range")
def clear_range(
    sheet_id: str,
    start: str = Query(..., description="Start cell in A1 notation"),
    end: str = Query(..., description="End cell in A1 notation"),
    db: Session = Depends(get_db),
) -> dict:
    """Clear all cells in a range."""
    try:
        start_row, start_col = parse_cell_ref(start)
        end_row, end_col = parse_cell_ref(end)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e

    count = cell_service.clear_range(db, sheet_id, start_row, start_col, end_row, end_col)
    return {"cleared": count}


@router.post("/sheet/{sheet_id}/paste")
def paste_cells(
    sheet_id: str,
    source_sheet_id: str = Query(...),
    source_start: str = Query(...),
    source_end: str = Query(...),
    target: str = Query(...),
    paste_type: str = Query("all"),
    db: Session = Depends(get_db),
) -> dict:
    """Copy/paste cells from source to target."""
    try:
        source_start_row, source_start_col = parse_cell_ref(source_start)
        source_end_row, source_end_col = parse_cell_ref(source_end)
        target_row, target_col = parse_cell_ref(target)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e

    # Get source cells
    source_cells = cell_service.get_cells_in_viewport(
        db,
        source_sheet_id,
        source_start_row,
        source_start_col,
        source_end_row,
        source_end_col,
    )

    # Calculate offset
    row_offset = target_row - source_start_row
    col_offset = target_col - source_start_col

    # Paste cells
    pasted = 0
    for cell in source_cells:
        new_row = cell.row + row_offset
        new_col = cell.col + col_offset

        if paste_type in ["all", "values"]:
            cell_service.set_cell(
                db,
                sheet_id,
                new_row,
                new_col,
                value=cell.value if paste_type != "formats" else None,
                formula=cell.formula if paste_type != "formats" else None,
                data_type=cell.data_type,
                create_version=False,
            )
        pasted += 1

    return {"pasted": pasted}
