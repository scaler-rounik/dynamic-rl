"""Embedded-font extraction for the in-place PDF editor.

PDFs embed their fonts (subset glyph binaries) inside the file. The browser
can't see these — without intervention the editor falls back to Google
Fonts substitutes, which are visually close but not pixel-identical to the
rasterized canvas. This endpoint extracts the actual font binary so the
overlay's ``@font-face`` can render with the same glyph outlines the canvas
was rasterized from, eliminating the visual jump on click.

Only TrueType / OpenType binaries are surfaced — those are what every modern
browser can render natively. Type 1 / CFF-only fonts return 415 so the
frontend's font-fallback chain takes over (Google Fonts substitution).
"""

from __future__ import annotations

import hashlib
from io import BytesIO

import pymupdf
from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.file import UploadedFile
from app.services.file_storage import resolve_storage_path

router = APIRouter(prefix="/files", tags=["pdf-fonts"])


# Browser-renderable font binary formats. Anything else (Type 1, raw CFF
# without an OpenType wrapper) gets rejected with 415 so the client knows
# to use the substitute font chain.
_RENDERABLE_EXT_TO_MIME: dict[str, str] = {
    "ttf": "font/ttf",
    "otf": "font/otf",
    "woff": "font/woff",
    "woff2": "font/woff2",
}


@router.get("/{file_id}/fonts/{xref}")
def get_embedded_font(
    file_id: str,
    xref: int,
    db: Session = DbSession,
) -> Response:
    """Return the raw font binary for one ``xref`` inside the PDF.

    The xref values come from ``LayoutSpan.font_xref`` in the layout
    response. The frontend ``@font-face``s the bytes under a synthetic
    family name (``pdf-font-{xref}``) and prepends that family to the
    edit overlay's font chain so the editable text matches the canvas.
    """
    row = db.get(UploadedFile, file_id)
    if row is None or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail=f"File {file_id} not found.")
    is_pdf = (row.content_type or "").lower() == "application/pdf" or row.name.lower().endswith(
        ".pdf"
    )
    if not is_pdf:
        raise HTTPException(
            status_code=400,
            detail="Font extraction is only available for PDF files.",
        )
    storage_path = resolve_storage_path(row.storage_path)
    if not storage_path.exists():
        raise HTTPException(
            status_code=410,
            detail="File content is no longer available.",
        )

    doc = pymupdf.open(str(storage_path))
    try:
        try:
            extracted = doc.extract_font(xref)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Could not extract font xref {xref}: {e}",
            ) from e

        # PyMuPDF returns a 4-tuple (basename, ext, type, content). On
        # older versions it can be a dict — handle both shapes defensively.
        if isinstance(extracted, dict):
            ext = (extracted.get("ext") or "").lower()
            content = extracted.get("content") or b""
        elif isinstance(extracted, tuple) and len(extracted) >= 4:
            ext = (extracted[1] or "").lower()
            content = extracted[3] or b""
        else:
            raise HTTPException(status_code=404, detail="Font has no embedded binary.")

        if not content:
            raise HTTPException(status_code=404, detail="Font has no embedded binary.")

        mime = _RENDERABLE_EXT_TO_MIME.get(ext)
        if mime is None:
            # Type 1, raw CFF, or anything else the browser can't render
            # without conversion. Tell the client so its substitution
            # path takes over instead of trying to load this URL.
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Embedded font format '{ext or 'unknown'}' is not browser-renderable.",
            )

        # Strong cache + ETag — embedded font bytes never change for a
        # given (file, xref) pair without the file itself changing.
        body = content if isinstance(content, bytes) else bytes(BytesIO(content).getvalue())
        etag = '"' + hashlib.sha1(body).hexdigest() + '"'  # noqa: S324 — non-crypto use
        return Response(
            content=body,
            media_type=mime,
            headers={
                "Cache-Control": "public, max-age=86400, immutable",
                "ETag": etag,
                # Browsers are picky about CORS for fonts even when the
                # request is same-origin in a Next.js dev rewrite. Allow
                # any origin since the bytes are public read-only.
                "Access-Control-Allow-Origin": "*",
            },
        )
    finally:
        doc.close()
