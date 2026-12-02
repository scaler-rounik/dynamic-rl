"""Per-file PDF edit persistence."""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, status
from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.file import UploadedFile
from app.models.pdf_edit import PdfEdit
from app.schemas.pdf_edits import (
    BlockEditPayload,
    EditsResponse,
    EditsUpsertRequest,
    ImageEditPayload,
)

# Bumped when the persisted blob shape changes incompatibly. v2 adds the
# top-level ``imageEdits`` map; v1 rows (just a flat block-id map) hydrate
# cleanly via the legacy-shape fallback in `get_edits` below.
CURRENT_PAYLOAD_VERSION = 2

router = APIRouter(prefix="/files", tags=["pdf-edits"])

# Single TypeAdapter for the discriminated union — Pydantic dispatches on
# the ``kind`` field at parse time. Using a TypeAdapter keeps validation in
# one place so callers don't have to know which variant they got.
_image_edit_adapter: TypeAdapter[ImageEditPayload] = TypeAdapter(ImageEditPayload)


def _ensure_file_exists(db: Session, file_id: str) -> None:
    # Excludes soft-deleted rows so edits can't be hydrated/saved against a
    # file the user has removed from Your Documents.
    exists = db.execute(
        select(UploadedFile.id).where(
            UploadedFile.id == file_id,
            UploadedFile.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if not exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found.",
        )


def _hydrate_payload(
    raw: dict[str, object],
) -> tuple[dict[str, BlockEditPayload], dict[str, ImageEditPayload]]:
    """Parse a stored blob into (text_edits, image_edits).

    Accepts both v1 (flat block-id → BlockEdit map) and v2 ({"edits", "imageEdits"})
    shapes. v1 detection: blob has no ``edits`` key but every value parses as a
    BlockEditPayload — treat it as the legacy text-only map.
    """
    edits: dict[str, BlockEditPayload] = {}
    images: dict[str, ImageEditPayload] = {}

    # v2 shape: explicit `edits` and optional `imageEdits` sub-maps.
    if isinstance(raw, dict) and "edits" in raw and isinstance(raw["edits"], dict):
        for bid, p in raw["edits"].items():
            try:
                edits[bid] = BlockEditPayload.model_validate(p)
            except Exception:
                continue
        image_blob = raw.get("imageEdits") or raw.get("image_edits") or {}
        if isinstance(image_blob, dict):
            for iid, p in image_blob.items():
                try:
                    images[iid] = _image_edit_adapter.validate_python(p)
                except Exception:
                    continue
        return edits, images

    # v1 shape: flat { block_id: BlockEdit } — re-key into v2's `edits`.
    if isinstance(raw, dict):
        for bid, p in raw.items():
            try:
                edits[bid] = BlockEditPayload.model_validate(p)
            except Exception:
                continue
    return edits, images


@router.get("/{file_id}/edits", response_model=EditsResponse)
def get_edits(file_id: str, db: Session = DbSession) -> EditsResponse:
    """Return all edit overrides stored for ``file_id``.

    A file with no saved edits returns an empty map (no 404), so the
    frontend can hydrate optimistically without a special-case branch.
    """
    _ensure_file_exists(db, file_id)
    row = db.get(PdfEdit, file_id)
    if not row:
        return EditsResponse(
            file_id=file_id,
            version=CURRENT_PAYLOAD_VERSION,
            edits={},
            image_edits={},
        )
    try:
        raw = json.loads(row.payload or "{}")
    except json.JSONDecodeError:
        # Corrupt blob — surface empty state rather than crash. The next
        # write from the client will overwrite the bad row.
        raw = {}
    edits, images = _hydrate_payload(raw if isinstance(raw, dict) else {})
    return EditsResponse(
        file_id=file_id,
        version=row.version,
        edits=edits,
        image_edits=images,
    )


@router.put("/{file_id}/edits", response_model=EditsResponse)
def put_edits(
    file_id: str,
    body: EditsUpsertRequest,
    db: Session = DbSession,
) -> EditsResponse:
    """Replace the entire edits state for ``file_id``.

    Whole-document semantics keep saves atomic — the frontend debounces and
    sends the full map every time, so we never end up with partially-saved
    state if a request fails mid-flight.
    """
    _ensure_file_exists(db, file_id)
    serialized = json.dumps(
        {
            "edits": {
                bid: p.model_dump(by_alias=True) for bid, p in body.edits.items()
            },
            "imageEdits": {
                iid: p.model_dump(by_alias=True)
                for iid, p in body.image_edits.items()
            },
        }
    )
    row = db.get(PdfEdit, file_id)
    if row is None:
        row = PdfEdit(
            file_id=file_id,
            payload=serialized,
            version=CURRENT_PAYLOAD_VERSION,
        )
        db.add(row)
    else:
        row.payload = serialized
        row.version = CURRENT_PAYLOAD_VERSION
    db.commit()
    return EditsResponse(
        file_id=file_id,
        version=CURRENT_PAYLOAD_VERSION,
        edits=body.edits,
        image_edits=body.image_edits,
    )
