"""Version API endpoints."""

import io
import re
import threading
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.version import (
    WorkbookVersionCreate,
    WorkbookVersionListResponse,
    WorkbookVersionResponse,
)
from app.services import export_service, version_service

router = APIRouter(prefix="/versions", tags=["Versions"])


@router.get("/workbook/{workbook_id}", response_model=WorkbookVersionListResponse)
def list_versions(
    workbook_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> WorkbookVersionListResponse:
    """Get all versions for a workbook."""
    versions, total = version_service.get_workbook_versions(
        db,
        workbook_id,
        skip=skip,
        limit=limit,
    )
    return WorkbookVersionListResponse(
        versions=[WorkbookVersionResponse.model_validate(v) for v in versions],
        total=total,
    )


@router.get("/workbook/{workbook_id}/latest", response_model=WorkbookVersionResponse)
def get_latest_version(
    workbook_id: str,
    db: Session = Depends(get_db),
) -> WorkbookVersionResponse:
    """Get the latest version for a workbook."""
    version = version_service.get_latest_version(db, workbook_id)
    if not version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No versions found for workbook {workbook_id}",
        )
    return WorkbookVersionResponse.model_validate(version)


@router.get("/{version_id}", response_model=WorkbookVersionResponse)
def get_version(
    version_id: int,
    db: Session = Depends(get_db),
) -> WorkbookVersionResponse:
    """Get a version by ID."""
    version = version_service.get_workbook_version(db, version_id)
    if not version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Version {version_id} not found",
        )
    return WorkbookVersionResponse.model_validate(version)


@router.post("", response_model=WorkbookVersionResponse, status_code=status.HTTP_201_CREATED)
def create_version(
    version_data: WorkbookVersionCreate,
    db: Session = Depends(get_db),
) -> WorkbookVersionResponse:
    """Create a version snapshot."""
    version = version_service.create_workbook_version(db, version_data)
    return WorkbookVersionResponse.model_validate(version)


@router.post(
    "/{version_id}/restore",
    response_model=WorkbookVersionResponse,
    summary="Restore workbook to a specific version",
    description="Reverts all cell changes made after the given version's timestamp.",
)
def restore_version(
    version_id: int,
    db: Session = Depends(get_db),
) -> WorkbookVersionResponse:
    """Restore a workbook to a previous version."""
    new_version = version_service.restore_workbook_version(db, version_id)
    if not new_version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Version {version_id} not found",
        )
    return WorkbookVersionResponse.model_validate(new_version)


@router.delete("/{version_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_version(
    version_id: int,
    db: Session = Depends(get_db),
) -> None:
    """Delete a version."""
    success = version_service.delete_workbook_version(db, version_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Version {version_id} not found",
        )


# One version export at a time per process (see export_version).
_EXPORT_LOCK = threading.Lock()


@router.get(
    "/{version_id}/export",
    summary="Export a specific version",
    description="Download a workbook at a specific version's state as .xlsx.",
    responses={
        200: {"description": "File download"},
        404: {"description": "Version not found"},
    },
)
def export_version(
    version_id: int = Path(..., description="Version ID to export"),
    format: Literal["xlsx"] = Query(
        "xlsx", description="Export format (only xlsx supported)"
    ),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export a workbook at the state of a specific version."""
    version = version_service.get_workbook_version(db, version_id)
    if not version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Version {version_id} not found",
        )

    workbook_id: str = version.workbook_id
    restore_point = version.created_at

    # Reconstruct the cells inside a savepoint, export, then roll back. The
    # reconstruction flushes, so each export briefly takes SQLite's write lock.
    # Two exports at once used to fail with "database is locked": each began
    # as a reader and then tried to upgrade to a writer while the other held the
    # lock, and SQLite refuses that upgrade at once instead of waiting on
    # busy_timeout. Exports now take turns, each in a fresh transaction.
    with _EXPORT_LOCK:
        db.rollback()  # drop the read transaction opened above
        savepoint = db.begin_nested()
        try:
            version_service.reconstruct_version_cells(db, workbook_id, restore_point)
            data, title = export_service.export_xlsx(db, workbook_id)
        finally:
            savepoint.rollback()
            db.rollback()

    safe_title: str = re.sub(r'[\x00-\x1f\x7f"\\]', "_", title)
    ascii_filename: str = f"{safe_title}.xlsx"
    encoded_filename: str = quote(f"{title}.xlsx", safe="")

    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{ascii_filename}"; '
                f"filename*=UTF-8''{encoded_filename}"
            ),
        },
    )
