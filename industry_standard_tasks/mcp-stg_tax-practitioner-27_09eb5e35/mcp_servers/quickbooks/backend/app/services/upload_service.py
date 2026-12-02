"""Shared file-upload helper (mirrors the rl_notion upload pattern).

Decodes a base64 data-URL, writes it under the BACKEND-owned upload dir
(``settings.upload_dir``) and returns the served path
``<api_prefix>/uploads/files/<folder>/<uuid>.<ext>`` — served by the backend's
own StaticFiles mount (see main.py). Callers persist only the returned path;
file bytes never land in the database. The served URL is routed through
``/api/...`` so the existing Next.js rewrite forwards it to the backend in
every environment (the frontend and backend are separate filesystems in prod).
"""

from __future__ import annotations

import base64
import binascii
from uuid import uuid4

from fastapi import HTTPException

from app.config import settings

# Backend-owned root for uploaded files (point at a persistent volume in prod via UPLOAD_DIR).
_UPLOAD_ROOT = settings.upload_dir
# Served URL prefix — under the API prefix so the Next `/api/*` rewrite forwards it to the backend.
_SERVED_PREFIX = f"{settings.api_prefix}/uploads/files"

# Folders an upload may target (guards against path traversal / arbitrary writes).
ALLOWED_FOLDERS = {
    "InvoiceAttachment",
    "EstimateAttachment",
    "CreditMemoAttachment",
    "SalesReceiptAttachment",
    "ExpenseAttachment",
    "BillAttachment",
}

# data-URL image subtype -> file extension. Only JPG/PNG are accepted; an absent
# subtype is rejected (we never coerce an unknown payload to .png, which would
# persist an extension/content mismatch).
_IMG_EXT = {"png": "png", "jpeg": "jpg", "jpg": "jpg"}

# Non-image document extensions allowed for attachments — PDF only. The extension
# comes from the *original filename* and is matched against this allowlist, so we
# never write an HTML/JS/SVG/executable into the served tree (stored-XSS / RCE guard).
_DOC_EXTS = {"pdf"}

# Cap the decoded payload — matches the "Max file size: 20 MB" shown in the UI.
_MAX_BYTES = 20 * 1024 * 1024  # 20 MB


def _decode_base64(b64: str) -> bytes:
    """Decode a base64 payload with the shared size cap, or raise 400/413."""
    # Reject before allocating the decode buffer: base64 is ~4/3 the byte size it encodes.
    if len(b64) > _MAX_BYTES // 3 * 4 + 4:
        raise HTTPException(status_code=413, detail="File exceeds the 20 MB limit")
    try:
        raw = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Malformed file data") from exc
    if len(raw) > _MAX_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds the 20 MB limit")
    return raw


def _resolve_ext(header: str, filename: str | None) -> str:
    """Pick a safe file extension from the data-URL mime / original filename, or raise 400.

    Images (``data:image/<subtype>``) are matched against the image allowlist; any other
    payload must carry an allowlisted document extension in its original filename.
    """
    if header.startswith("data:image/"):
        subtype = header[len("data:image/"):].split(";", 1)[0].lower()
        ext = _IMG_EXT.get(subtype)
        if ext is None:
            raise HTTPException(status_code=400, detail=f"Unsupported image type: {subtype}")
        return ext
    name_ext = filename.rsplit(".", 1)[-1].lower() if filename and "." in filename else ""
    if name_ext not in _DOC_EXTS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: .{name_ext or '?'}")
    return name_ext


def save_upload(data_url: str, folder: str, filename: str | None = None) -> tuple[str, int]:
    """Write a base64 data-URL under the upload dir; return ``(served_url, size_bytes)``."""
    if folder not in ALLOWED_FOLDERS:
        raise HTTPException(status_code=400, detail=f"Unknown upload folder: {folder}")
    header, sep, b64 = data_url.partition(",")
    if not sep or not header.startswith("data:"):
        raise HTTPException(status_code=400, detail="Expected a data URL")
    # Require base64 transfer encoding; URL-encoded payloads aren't supported.
    if ";base64" not in header:
        raise HTTPException(status_code=400, detail="Expected a base64-encoded data URL")
    ext = _resolve_ext(header, filename)
    raw = _decode_base64(b64)
    target_dir = _UPLOAD_ROOT / folder
    target_dir.mkdir(parents=True, exist_ok=True)
    out_name = f"{uuid4().hex}.{ext}"
    (target_dir / out_name).write_bytes(raw)
    return f"{_SERVED_PREFIX}/{folder}/{out_name}", len(raw)
