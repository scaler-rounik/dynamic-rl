"""
Spreadsheet (CSV) Imports API
=============================

Backs the "Spreadsheet Imports" page. Returns the list of uploaded
spreadsheets with their import status, imported-transaction counts, and
failed-row counts.

Base URL: ``/api/csv_imports``

The list endpoint mirrors the query surface of the reference TaxJar page:
filtering by ``status``/``filename``/date range and sorting by
``attached_file`` (filename), ``created_at``, or ``status``.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import List, Literal, Optional

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import asc, desc
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.csv_import import CsvImport
from app.services.csv_import_files import failed_rows_csv, resolve_source

router = APIRouter(prefix="/csv_imports", tags=["csv_imports"])


# =============================================================================
# Pydantic Schemas
# =============================================================================


class CsvImportEntry(BaseModel):
    """A single spreadsheet import row."""

    id: int = Field(..., description="Unique identifier of the import.", examples=[961134])
    filename: str = Field(
        ..., description="Original name of the uploaded spreadsheet.", examples=["taxjar_import.csv"]
    )
    imported_transactions: Optional[int] = Field(
        None,
        description="Number of transactions imported. Null when the import failed entirely.",
        examples=[116],
    )
    failed_rows: Optional[int] = Field(
        None,
        description="Number of rows that failed to import. Null when the import failed entirely.",
        examples=[0],
    )
    created_at: datetime = Field(..., description="When the import was created (ISO 8601).")
    status: str = Field(
        ...,
        description="Processing status: pending, processing, failed, cancelled, or completed.",
        examples=["completed"],
    )

    class Config:
        from_attributes = True


class CsvImportListResponse(BaseModel):
    """Response for listing spreadsheet imports."""

    csv_imports: List[CsvImportEntry] = Field(
        ..., description="Imports matching the query, ordered by the requested sort (default: created_at desc)."
    )
    total: int = Field(..., description="Total number of imports matching the filters.")


# =============================================================================
# Endpoint
# =============================================================================

# Maps the reference sort keys (as used in the page's sort links) to columns.
_SORT_COLUMNS = {
    "attached_file": CsvImport.filename,
    "filename": CsvImport.filename,
    "created_at": CsvImport.created_at,
    "status": CsvImport.status,
}


@router.get("", response_model=CsvImportListResponse, summary="List spreadsheet imports")
@router.get("/", response_model=CsvImportListResponse, include_in_schema=False)
def list_csv_imports(
    status: Optional[str] = Query(
        None, description="Filter by exact status (pending/processing/failed/cancelled/completed)."
    ),
    filename: Optional[str] = Query(
        None, description="Case-insensitive substring match on the filename."
    ),
    start: Optional[str] = Query(
        None, description="Only imports created on or after this date (YYYY-MM-DD or MM/DD/YYYY)."
    ),
    end: Optional[str] = Query(
        None, description="Only imports created on or before this date (YYYY-MM-DD or MM/DD/YYYY)."
    ),
    sort: str = Query("created_at", description="Sort column: attached_file, created_at, or status."),
    direction: Literal["asc", "desc"] = Query("desc", description="Sort direction."),
    db: Session = DbSession,
) -> CsvImportListResponse:
    query = db.query(CsvImport)

    if status:
        query = query.filter(CsvImport.status == status)
    if filename:
        query = query.filter(CsvImport.filename.ilike(f"%{filename}%"))
    if start:
        query = query.filter(CsvImport.created_at >= _parse_date(start, "start"))
    if end:
        # Inclusive end-of-day so a bare date matches everything on that day.
        end_dt = _parse_date(end, "end").replace(hour=23, minute=59, second=59)
        query = query.filter(CsvImport.created_at <= end_dt)

    total = query.count()

    sort_column = _SORT_COLUMNS.get(sort, CsvImport.created_at)
    order = desc if direction == "desc" else asc
    # Stable tie-break on id so equal sort keys keep a deterministic order.
    query = query.order_by(order(sort_column), desc(CsvImport.id))

    rows = query.all()
    return CsvImportListResponse(
        csv_imports=[CsvImportEntry.model_validate(row) for row in rows],
        total=total,
    )


@router.get(
    "/{import_id}/failures",
    summary="Download the failed rows of an import as CSV",
    response_class=Response,
)
def download_failed_rows(import_id: int, db: Session = DbSession) -> Response:
    """Return the failed rows of an import as a downloadable CSV attachment.

    Only imports that actually have failed rows produce a file; anything else
    (unknown id, missing source file, or no failed rows) returns 404.
    """
    record = db.get(CsvImport, import_id)
    if record is None:
        raise HTTPException(status_code=404, detail="CSV import not found")

    # Only completed imports that reported failed rows are downloadable — this
    # mirrors when the UI renders the failed-count as a link (failed imports show
    # a dash, clean imports show a plain "0").
    if not record.failed_rows:
        raise HTTPException(status_code=404, detail="No failed rows for this import")

    # Guard against path traversal from the stored filename (defense in depth).
    source = resolve_source(record.filename)
    if source is None or not source.exists():
        raise HTTPException(status_code=404, detail="Source file not found")

    csv_text = failed_rows_csv(source)
    if not csv_text:
        raise HTTPException(status_code=404, detail="No failed rows for this import")

    # Sanitize the download name so it can't break the Content-Disposition header
    # (strip quotes / CR / LF and anything not filename-safe).
    stem = record.filename.rsplit(".", 1)[0]
    safe_stem = re.sub(r"[^A-Za-z0-9._-]", "_", stem) or "failed_rows"
    download_name = f"{safe_stem}_failed_rows.csv"
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{download_name}"'},
    )


def _parse_date(value: str, field: str) -> datetime:
    """Parse a YYYY-MM-DD or MM/DD/YYYY date, raising 400 on invalid input."""
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    raise HTTPException(
        status_code=400,
        detail=f"Invalid {field} date '{value}'. Use YYYY-MM-DD or MM/DD/YYYY.",
    )
