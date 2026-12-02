"""Cell changes endpoint for Show Changes panel."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_db
from app.models.cell_version import CellVersion
from app.models.sheet import Sheet
from app.utils.cell_utils import col_to_letter, parse_cell_ref, parse_range_ref

router = APIRouter(prefix="/cell-changes", tags=["cell-changes"])


class CellChangeUser(BaseModel):
    """User info for a cell change."""

    id: int = Field(..., description="User ID")
    name: str = Field(..., description="User display name")
    email: str = Field(..., description="User email")


class CellChangeEntry(BaseModel):
    """A single cell change entry for the Changes panel."""

    id: int = Field(..., description="Change version ID")
    sheet_name: str = Field(..., description="Sheet name (e.g. Sheet1)")
    cell_ref: str = Field(..., description="Cell reference in A1 notation (e.g. V273)")
    change_type: str = Field(..., description="Type of change: create, update, delete")
    old_value: str | None = Field(None, description="Previous cell value")
    new_value: str | None = Field(None, description="New cell value")
    user: CellChangeUser | None = Field(None, description="User who made the change")
    created_at: str = Field(..., description="ISO timestamp of the change")
    batch_id: str | None = Field(None, description="Batch ID grouping changes from a single operation (e.g. paste)")


class CellChangesResponse(BaseModel):
    """Response for cell changes endpoint."""

    changes: list[CellChangeEntry] = Field(
        default_factory=list, description="List of cell changes",
    )
    total: int = Field(0, description="Total number of changes")


@router.get(
    "/workbook/{workbook_id}",
    response_model=CellChangesResponse,
    summary="Get cell changes for a workbook",
    description="Returns cell change history for the Show Changes panel.",
)
def get_cell_changes(
    workbook_id: str,
    limit: int = Query(100, ge=1, le=500, description="Max entries to return"),
    offset: int = Query(0, ge=0, description="Number of entries to skip"),
    sheet_name: str | None = Query(None, description="Filter by sheet name"),
    days: int | None = Query(None, ge=1, le=180, description="Filter by last N days"),
    cell_ref: str | None = Query(None, description="Filter by cell reference (e.g. A1 or A1:B5)"),
    after: str | None = Query(None, description="Filter changes after ISO timestamp"),
    before: str | None = Query(None, description="Filter changes before ISO timestamp"),
    cell_range: str | None = Query(None, description="Filter by cell range in A1:B2 notation (e.g. A1:D10)"),
    db: Session = Depends(get_db),
) -> CellChangesResponse:
    """Get cell changes for a workbook, joined with sheet and user info."""
    # Get all sheet IDs for this workbook
    sheet_stmt = select(Sheet).where(
        Sheet.workbook_id == workbook_id,
        Sheet.is_deleted.is_(False),
    )
    sheets: list[Sheet] = list(db.execute(sheet_stmt).scalars().all())
    sheet_name_map: dict[str, str] = {s.id: s.name for s in sheets}

    # Filter sheet IDs by name if specified
    if sheet_name is not None:
        sheet_ids: list[str] = [s.id for s in sheets if s.name == sheet_name]
    else:
        sheet_ids = [s.id for s in sheets]

    if not sheet_ids:
        return CellChangesResponse(changes=[], total=0)

    # Build base filter conditions
    base_conditions: list[ColumnElement[bool]] = [CellVersion.sheet_id.in_(sheet_ids)]
    if days is not None:
        cutoff: datetime = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
        base_conditions.append(CellVersion.created_at >= cutoff)
    if cell_ref is not None:
        if ":" in cell_ref:
            # Range filter e.g. "A1:B5"
            (start_row, start_col), (end_row, end_col) = parse_range_ref(cell_ref)
            base_conditions.append(CellVersion.row >= start_row)
            base_conditions.append(CellVersion.row <= end_row)
            base_conditions.append(CellVersion.col >= start_col)
            base_conditions.append(CellVersion.col <= end_col)
        else:
            # Single cell filter e.g. "A1"
            ref_row, ref_col = parse_cell_ref(cell_ref)
            base_conditions.append(CellVersion.row == ref_row)
            base_conditions.append(CellVersion.col == ref_col)
    if after is not None:
        after_dt: datetime = datetime.fromisoformat(after.replace("Z", "+00:00")).replace(tzinfo=None)
        base_conditions.append(CellVersion.created_at > after_dt)
    if before is not None:
        before_dt: datetime = datetime.fromisoformat(before.replace("Z", "+00:00")).replace(tzinfo=None)
        base_conditions.append(CellVersion.created_at <= before_dt)

    if cell_range is not None:
        try:
            (start_row, start_col), (end_row, end_col) = parse_range_ref(cell_range)
            # Ensure start <= end
            row_min: int = min(start_row, end_row)
            row_max: int = max(start_row, end_row)
            col_min: int = min(start_col, end_col)
            col_max: int = max(start_col, end_col)
            base_conditions.append(CellVersion.row >= row_min)
            base_conditions.append(CellVersion.row <= row_max)
            base_conditions.append(CellVersion.col >= col_min)
            base_conditions.append(CellVersion.col <= col_max)
        except ValueError:
            # Invalid range format — ignore filter
            pass

    # Count total
    count_stmt = select(func.count(CellVersion.id)).where(*base_conditions)
    total: int = db.execute(count_stmt).scalar() or 0

    # Get changes with user info
    changes_stmt = (
        select(CellVersion)
        .options(joinedload(CellVersion.user))
        .where(*base_conditions)
        .order_by(CellVersion.created_at.desc(), CellVersion.id.desc())
        .limit(limit)
        .offset(offset)
    )
    versions: list[CellVersion] = list(
        db.execute(changes_stmt).scalars().unique().all()
    )

    # Build response
    entries: list[CellChangeEntry] = []
    for v in versions:
        col_letter: str = col_to_letter(v.col)
        v_cell_ref: str = f"{col_letter}{v.row + 1}"
        v_sheet_name: str = sheet_name_map.get(v.sheet_id, "Sheet")

        user_info: CellChangeUser | None = None
        if v.user is not None:
            user_info = CellChangeUser(
                id=v.user.id,
                name=v.user.name or v.user.email,
                email=v.user.email,
            )

        entries.append(
            CellChangeEntry(
                id=v.id,
                sheet_name=v_sheet_name,
                cell_ref=v_cell_ref,
                change_type=v.change_type or "update",
                old_value=v.value,
                new_value=v.new_value,
                user=user_info,
                created_at=v.created_at.isoformat() + "Z",
                batch_id=v.batch_id,
            )
        )

    return CellChangesResponse(changes=entries, total=total)
