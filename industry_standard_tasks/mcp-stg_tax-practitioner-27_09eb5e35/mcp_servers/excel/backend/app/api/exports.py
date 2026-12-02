"""Export endpoint for downloading workbooks in various formats."""

import io
import re
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.services import export_service

router = APIRouter(prefix="/workbooks", tags=["Export"])

CONTENT_TYPES: dict[str, str] = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
    "csv-utf8": "text/csv; charset=utf-8",
    "csv": "text/csv; charset=utf-8",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
}

EXTENSIONS: dict[str, str] = {
    "xlsx": "xlsx",
    "pdf": "pdf",
    "csv-utf8": "csv",
    "csv": "csv",
    "ods": "ods",
}


@router.get(
    "/{workbook_id}/export",
    summary="Export a workbook",
    description="Download a workbook in the specified format.",
    responses={
        200: {"description": "File download"},
        404: {"description": "Workbook not found"},
    },
)
def export_workbook(
    workbook_id: str,
    format: Literal["xlsx", "pdf", "csv-utf8", "csv", "ods"] = Query(
        ..., description="Export format"
    ),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export a workbook in the specified format."""
    try:
        if format == "xlsx":
            data, title = export_service.export_xlsx(db, workbook_id)
        elif format == "pdf":
            data, title = export_service.export_pdf(db, workbook_id)
        elif format in ("csv", "csv-utf8"):
            utf8_bom: bool = format == "csv-utf8"
            data, title = export_service.export_csv(
                db, workbook_id, utf8_bom=utf8_bom
            )
        elif format == "ods":
            data, title = export_service.export_ods(db, workbook_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    ext: str = EXTENSIONS[format]
    content_type: str = CONTENT_TYPES[format]

    # Sanitize filename: strip control chars and quotes
    safe_title: str = re.sub(r'[\x00-\x1f\x7f"\\]', "_", title)
    ascii_filename: str = f"{safe_title}.{ext}"
    # RFC 5987 encoded filename for non-ASCII support
    encoded_filename: str = quote(f"{title}.{ext}", safe="")

    return StreamingResponse(
        io.BytesIO(data),
        media_type=content_type,
        headers={
            "Content-Disposition": (
                f'attachment; filename="{ascii_filename}"; '
                f"filename*=UTF-8''{encoded_filename}"
            ),
        },
    )
