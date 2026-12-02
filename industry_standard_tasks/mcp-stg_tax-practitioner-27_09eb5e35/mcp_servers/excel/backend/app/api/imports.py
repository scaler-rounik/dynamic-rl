"""Import endpoint for uploading files and creating workbooks."""

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.workbook import WorkbookResponse
from app.services import import_service

logger: logging.Logger = logging.getLogger(__name__)

router = APIRouter(prefix="/workbooks", tags=["Import"])


@router.post(
    "/import",
    response_model=WorkbookResponse,
    summary="Import a workbook from file",
    description="Upload an .xlsx file to create a new workbook.",
    responses={
        200: {"description": "Workbook created from uploaded file"},
        400: {"description": "Invalid file type"},
    },
)
async def import_workbook(
    file: UploadFile = File(..., description="The .xlsx file to import"),
    db: Session = Depends(get_db),
) -> WorkbookResponse:
    """Import an .xlsx file and create a new workbook."""
    filename: str = file.filename or "upload.xlsx"

    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .xlsx files are supported.",
        )

    file_bytes: bytes = await file.read()

    # Use owner_id = 1 as default (same pattern as workbook creation)
    owner_id: int = 1

    try:
        workbook = import_service.import_xlsx(db, file_bytes, filename, owner_id)
    except Exception as exc:
        logger.exception("Failed to import file: %s", filename)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to import file.",
        ) from exc

    return WorkbookResponse.model_validate(workbook)
