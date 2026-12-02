"""Per-file PDF text annotations (highlight / underline / strikethrough)."""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.file import UploadedFile
from app.models.pdf_annotation import PdfAnnotation
from app.schemas.pdf_annotations import (
    AnnotationItem,
    AnnotationsResponse,
    AnnotationsUpsertRequest,
)

CURRENT_PAYLOAD_VERSION = 1

router = APIRouter(prefix="/files", tags=["pdf-annotations"])


def _ensure_file_exists(db: Session, file_id: str) -> None:
    exists = db.execute(
        select(UploadedFile.id).where(UploadedFile.id == file_id)
    ).scalar_one_or_none()
    if not exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found.",
        )


@router.get("/{file_id}/annotations", response_model=AnnotationsResponse)
def get_annotations(file_id: str, db: Session = DbSession) -> AnnotationsResponse:
    """Return all stored text annotations for ``file_id`` (empty list if none)."""
    _ensure_file_exists(db, file_id)
    row = db.get(PdfAnnotation, file_id)
    if not row:
        return AnnotationsResponse(
            file_id=file_id, version=CURRENT_PAYLOAD_VERSION, annotations=[]
        )
    try:
        raw = json.loads(row.payload or "[]")
    except json.JSONDecodeError:
        raw = []
    annotations: list[AnnotationItem] = []
    if isinstance(raw, list):
        for entry in raw:
            try:
                annotations.append(AnnotationItem.model_validate(entry))
            except Exception:
                # Skip individual bad entries rather than crash hydration.
                continue
    return AnnotationsResponse(
        file_id=file_id, version=row.version, annotations=annotations
    )


@router.put("/{file_id}/annotations", response_model=AnnotationsResponse)
def put_annotations(
    file_id: str,
    body: AnnotationsUpsertRequest,
    db: Session = DbSession,
) -> AnnotationsResponse:
    """Replace the entire annotations array for ``file_id``."""
    _ensure_file_exists(db, file_id)
    payload = json.dumps([a.model_dump() for a in body.annotations])
    row = db.get(PdfAnnotation, file_id)
    if row:
        row.payload = payload
        row.version = CURRENT_PAYLOAD_VERSION
    else:
        row = PdfAnnotation(
            file_id=file_id,
            payload=payload,
            version=CURRENT_PAYLOAD_VERSION,
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    return AnnotationsResponse(
        file_id=file_id, version=row.version, annotations=body.annotations
    )
