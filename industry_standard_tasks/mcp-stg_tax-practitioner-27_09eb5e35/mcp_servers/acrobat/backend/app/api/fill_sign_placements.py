"""Per-file fill-and-sign placement persistence."""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.file import UploadedFile
from app.models.fill_sign_placement import FillSignPlacement
from app.schemas.fill_sign_placements import (
    PlacementItem,
    PlacementsResponse,
    PlacementsUpsertRequest,
)

CURRENT_PAYLOAD_VERSION = 1

router = APIRouter(prefix="/files", tags=["fill-sign-placements"])


def _ensure_file_exists(db: Session, file_id: str) -> None:
    exists = db.execute(
        select(UploadedFile.id).where(UploadedFile.id == file_id)
    ).scalar_one_or_none()
    if not exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found.",
        )


@router.get("/{file_id}/placements", response_model=PlacementsResponse)
def get_placements(file_id: str, db: Session = DbSession) -> PlacementsResponse:
    """Return all fill-sign placements for `file_id` (empty list if none)."""
    _ensure_file_exists(db, file_id)
    row = db.get(FillSignPlacement, file_id)
    if not row:
        return PlacementsResponse(
            file_id=file_id, version=CURRENT_PAYLOAD_VERSION, placements=[]
        )
    try:
        raw = json.loads(row.payload or "[]")
    except json.JSONDecodeError:
        raw = []
    placements: list[PlacementItem] = []
    if isinstance(raw, list):
        for entry in raw:
            try:
                placements.append(PlacementItem.model_validate(entry))
            except Exception:
                continue
    return PlacementsResponse(
        file_id=file_id, version=row.version, placements=placements
    )


@router.put("/{file_id}/placements", response_model=PlacementsResponse)
def put_placements(
    file_id: str,
    body: PlacementsUpsertRequest,
    db: Session = DbSession,
) -> PlacementsResponse:
    """Replace the entire placements array for `file_id`."""
    _ensure_file_exists(db, file_id)
    payload = json.dumps([p.model_dump() for p in body.placements])
    row = db.get(FillSignPlacement, file_id)
    if row:
        row.payload = payload
        row.version = CURRENT_PAYLOAD_VERSION
    else:
        row = FillSignPlacement(
            file_id=file_id,
            payload=payload,
            version=CURRENT_PAYLOAD_VERSION,
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    return PlacementsResponse(
        file_id=file_id, version=row.version, placements=body.placements
    )
