"""PDF layout analysis endpoints.

The frontend calls these once per file open to get role-tagged blocks +
images + columns + tables. The result is cached on disk keyed by content
sha256 so repeat opens are instant.
"""

from __future__ import annotations

import hashlib
import json

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.file import UploadedFile
from app.models.pdf_layout_cache import PdfLayoutCache
from app.schemas.pdf_layout import LayoutResponse
from app.services.file_storage import resolve_storage_path
from app.services.pdf_layout import (
    CURRENT_LAYOUT_VERSION,
    analyze_pdf,
    analyze_pdf_page,
)

router = APIRouter(prefix="/files", tags=["pdf-layout"])


def _hash_file(path: object) -> str:
    h = hashlib.sha256()
    with open(str(path), "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_or_recompute(
    db: Session,
    file_id: str,
    page: int | None,
) -> LayoutResponse:
    row = db.get(UploadedFile, file_id)
    if row is None or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail=f"File {file_id} not found.")
    is_pdf = (row.content_type or "").lower() == "application/pdf" or row.name.lower().endswith(
        ".pdf"
    )
    if not is_pdf:
        raise HTTPException(
            status_code=400,
            detail="Layout analysis is only available for PDF files.",
        )
    storage_path = resolve_storage_path(row.storage_path)
    if not storage_path.exists():
        raise HTTPException(
            status_code=410,
            detail="File content is no longer available.",
        )

    digest = _hash_file(storage_path)
    cached = db.get(PdfLayoutCache, file_id)
    # Only the full-document analysis is cacheable as one blob. Single-page
    # requests still consult the cache: if the full doc is cached and matches
    # the current digest, slice the requested page out of it; otherwise fall
    # through to a single-page analysis (which is faster than analyzing all
    # pages just to satisfy one request).
    if (
        cached is not None
        and cached.content_sha256 == digest
        and cached.version == CURRENT_LAYOUT_VERSION
    ):
        try:
            payload = json.loads(cached.payload)
            full = LayoutResponse.model_validate(payload)
            if page is None:
                return full
            for p in full.pages:
                if p.page == page:
                    return LayoutResponse(
                        file_id=full.file_id,
                        version=full.version,
                        page_count=full.page_count,
                        pages=[p],
                    )
            # Page not present in cache (shouldn't happen, but recompute).
        except Exception:
            # Corrupt cache — recompute below.
            pass

    if page is None:
        result = analyze_pdf(storage_path, file_id)
        # Persist as the cache.
        serialized = json.dumps(result.model_dump(by_alias=True))
        if cached is None:
            cached = PdfLayoutCache(
                file_id=file_id,
                content_sha256=digest,
                payload=serialized,
                version=CURRENT_LAYOUT_VERSION,
            )
            db.add(cached)
        else:
            cached.content_sha256 = digest
            cached.payload = serialized
            cached.version = CURRENT_LAYOUT_VERSION
        db.commit()
        return result

    # Single page: don't cache; the user will probably scroll and trigger
    # the full analysis next anyway.
    return analyze_pdf_page(storage_path, file_id, page)


@router.get("/{file_id}/layout", response_model=LayoutResponse)
def get_layout(
    file_id: str,
    db: Session = DbSession,
    page: int | None = Query(
        default=None,
        ge=1,
        description="If provided, return layout for this 1-based page only.",
    ),
) -> LayoutResponse:
    """Return PyMuPDF layout analysis for a stored PDF.

    With no ``page`` query, returns all pages and caches the result keyed
    on the file's current sha256. With ``page=N``, returns only that page
    (cached path used when available).
    """
    try:
        return _load_or_recompute(db, file_id, page)
    except HTTPException:
        raise
    except ValueError as e:
        # Page-out-of-range from the service.
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception as e:
        # Defensive: a corrupt PDF shouldn't 500 — surface 422 with detail.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Could not analyze PDF layout: {e}",
        ) from e
