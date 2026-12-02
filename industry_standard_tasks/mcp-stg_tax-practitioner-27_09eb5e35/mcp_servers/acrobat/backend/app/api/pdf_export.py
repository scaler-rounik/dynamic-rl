"""POST /api/files/{id}/export — return the PDF with all edits baked in.

This is the "Save as PDF" endpoint that closes the loop on the in-place
editor: the JSON edit metadata stored under /api/files/{id}/edits gets
materialized into a real PDF the user can download, share, or open in any
other reader.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.api.pdf_layout import _hash_file
from app.api.pdf_edits import _hydrate_payload
from app.models.file import UploadedFile
from app.models.pdf_annotation import PdfAnnotation
from app.models.pdf_edit import PdfEdit
from app.models.pdf_layout_cache import PdfLayoutCache
from app.schemas.pdf_annotations import AnnotationItem
from app.schemas.pdf_edits import ImageReplaceEdit
from app.schemas.pdf_layout import LayoutResponse
from app.services.file_storage import resolve_storage_path
from app.services.pdf_layout import CURRENT_LAYOUT_VERSION, analyze_pdf
from app.services.pdf_rebake import rebake_pdf

router = APIRouter(prefix="/files", tags=["pdf-export"])


@router.post("/{file_id}/export")
def export_pdf(file_id: str, db: Session = DbSession) -> Response:
    """Bake all stored edits into a downloadable PDF.

    Pulls the original bytes off disk, the layout response (recomputing
    if the cache is stale), and the user's text + image overrides; runs
    them through the rebake pipeline and streams the result back. The
    response is `application/pdf` with `Content-Disposition: attachment`
    so the browser triggers a download.
    """
    file_row = db.get(UploadedFile, file_id)
    if file_row is None or file_row.deleted_at is not None:
        raise HTTPException(status_code=404, detail=f"File {file_id} not found.")
    is_pdf = (file_row.content_type or "").lower() == "application/pdf" or (
        file_row.name.lower().endswith(".pdf")
    )
    if not is_pdf:
        raise HTTPException(
            status_code=400,
            detail="Export is only available for PDF files.",
        )
    storage_path = resolve_storage_path(file_row.storage_path)
    if not storage_path.exists():
        raise HTTPException(
            status_code=410,
            detail="File content is no longer available.",
        )

    # Layout — prefer cached, recompute if absent or stale (file bytes
    # changed since the last analysis).
    digest = _hash_file(storage_path)
    cache = db.get(PdfLayoutCache, file_id)
    layout: LayoutResponse
    if (
        cache is not None
        and cache.content_sha256 == digest
        and cache.version == CURRENT_LAYOUT_VERSION
    ):
        try:
            layout = LayoutResponse.model_validate(json.loads(cache.payload))
        except Exception:
            layout = analyze_pdf(storage_path, file_id)
    else:
        layout = analyze_pdf(storage_path, file_id)

    # Edits.
    edit_row = db.get(PdfEdit, file_id)
    text_edits: dict = {}
    image_edits: dict = {}
    if edit_row is not None:
        try:
            raw = json.loads(edit_row.payload or "{}")
        except json.JSONDecodeError:
            raw = {}
        if isinstance(raw, dict):
            text_edits, image_edits = _hydrate_payload(raw)

    # Annotations — bake highlights / shapes / freehand into native PDF
    # annotations so they survive in any reader, not just our editor.
    annotations: list[AnnotationItem] = []
    annot_row = db.get(PdfAnnotation, file_id)
    if annot_row is not None:
        try:
            raw = json.loads(annot_row.payload or "[]")
        except json.JSONDecodeError:
            raw = []
        if isinstance(raw, list):
            for entry in raw:
                try:
                    annotations.append(AnnotationItem.model_validate(entry))
                except Exception:
                    continue

    # Resolve replacement file bytes for any "replace" image edits before
    # we touch the rebake — keeps the rebake service pure.
    replacement_bytes_by_file_id: dict[str, bytes] = {}
    for image_edit in image_edits.values():
        if isinstance(image_edit, ImageReplaceEdit):
            rep_id = image_edit.replace_file_id
            if rep_id in replacement_bytes_by_file_id:
                continue
            rep_row = db.get(UploadedFile, rep_id)
            if rep_row is None or rep_row.deleted_at is not None:
                continue
            rep_path = resolve_storage_path(rep_row.storage_path)
            if not rep_path.exists():
                continue
            with rep_path.open("rb") as fh:
                replacement_bytes_by_file_id[rep_id] = fh.read()

    try:
        new_bytes = rebake_pdf(
            storage_path,
            layout,
            text_edits,
            image_edits,
            replacement_bytes_by_file_id,
            annotations=annotations,
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Could not rebake PDF: {e}",
        ) from e

    # Strip the .pdf extension from the source name and append "-edited.pdf"
    # so the user can tell the rebaked download apart from the original at
    # a glance.
    base = file_row.name
    if base.lower().endswith(".pdf"):
        base = base[: -len(".pdf")]
    out_name = f"{base}-edited.pdf"

    return Response(
        content=new_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{out_name}"',
            "Cache-Control": "no-store",
        },
    )
