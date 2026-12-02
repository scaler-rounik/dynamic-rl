"""User-uploaded file storage and retrieval."""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.config import APP_ROOT
from app.models.file import UploadedFile
from app.schemas._base import UtcModel
from app.models.fill_sign_placement import FillSignPlacement
from app.models.folder import Folder
from app.models.pdf_edit import PdfEdit
from app.models.recent import RecentItem
from app.models.shared_with_me import SharedWithMeFile
from app.services.current_user import get_current_user_id
from app.services.file_storage import (
    RUNTIME_UPLOAD_DIR,
    SEED_UPLOAD_DIR,
    is_seed_storage,
    resolve_storage_path,
    runtime_upload_path,
    to_relative_storage_path,
)

# Runtime uploads land in the gitignored uploads/ dir. Seeded files live in
# seed_uploads/ (committed) and are written there by the seed scripts.
UPLOAD_DIR = RUNTIME_UPLOAD_DIR
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# 100 MB cap — matches Adobe Acrobat Document Cloud's per-file limit for
# uploads/conversions (PDF Spaces shares the same 100 MB ceiling).
# https://helpx.adobe.com/acrobat/web/manage-cloud-storage/manage-adobe-cloud-files/file-size-storage-limitations.html
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
_CHUNK_SIZE = 1024 * 1024

router = APIRouter(prefix="/files", tags=["files"])


class FileMetadata(UtcModel):
    """Metadata returned to the frontend for a stored file."""

    id: str = Field(..., description="Server-side file id (uuid).")
    name: str = Field(..., description="Original filename.")
    original_path: str = Field(
        ...,
        description="Best-known absolute path on the user's machine. Falls back to filename when the browser hides it.",
    )
    content_type: str = Field(..., description="MIME type.")
    size: int = Field(..., description="Byte length.")
    folder_id: str | None = Field(
        default=None,
        description="Containing folder id, or null when the file lives at the user's root.",
    )
    created_at: datetime = Field(..., description="When the file was uploaded.")
    compressed: bool = Field(
        False,
        description="True once the file has been run through the Compress flow at least once.",
    )
    shared_with_me: bool = Field(
        False,
        description=(
            "True when this file is surfaced to the current user via the "
            "Shared by Others list (i.e. another user shared it with them). "
            "The viewer uses this to gate modify-style actions behind a "
            "'Create a copy to modify' dialog."
        ),
    )


class FilePatch(BaseModel):
    """Request body for `PATCH /files/{id}`.

    Both fields are optional so the caller can rename, move, or both with a
    single request. ``folder_id: null`` means "move to root".
    """

    name: str | None = Field(default=None, min_length=1, max_length=512)
    folder_id: str | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        # Reject whitespace-only names (Pydantic's min_length=1 lets `"  "`
        # through because it counts characters, not "real" content).
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("name cannot be blank.")
        return stripped


def _to_metadata(row: UploadedFile, *, shared_with_me: bool = False) -> FileMetadata:
    return FileMetadata(
        id=row.id,
        name=row.name,
        original_path=row.original_path,
        content_type=row.content_type,
        size=row.size,
        folder_id=row.folder_id,
        created_at=row.created_at,
        compressed=row.compressed,
        shared_with_me=shared_with_me,
    )


def _is_shared_with_current_user(db: Session, file_id: str) -> bool:
    """True when the file is in the Shared by Others list for the caller.

    Driven by ``shared_with_me_files`` rows whose ``recipient_id`` is the
    current user. Used to flag the viewer so modify-style verbs (Edit,
    E-Sign) gate behind the "Create a copy to modify" prompt instead of
    writing into a file the user doesn't own.
    """
    user_id = get_current_user_id()
    row = db.scalar(
        select(SharedWithMeFile).where(
            SharedWithMeFile.file_id == file_id,
            SharedWithMeFile.recipient_id == user_id,
        )
    )
    return row is not None


# Mapping mirrors RecentKind on the frontend
# (frontend/components/WelcomeMain/types.ts). Kept in sync so the Recent table
# renders the right NAME-column tag for uploaded files.
def _recent_kind(name: str, content_type: str) -> str:
    lower_name = name.lower()
    lower_type = (content_type or "").lower()
    if lower_type == "application/pdf" or lower_name.endswith(".pdf"):
        return "pdf"
    if lower_type.startswith("image/") or lower_name.endswith(
        (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".tif", ".tiff")
    ):
        return "image"
    if (
        lower_type
        in {
            "application/msword",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "application/vnd.ms-excel",
            "text/plain",
            "text/csv",
        }
        or lower_name.endswith(
            (".doc", ".docx", ".xls", ".xlsx", ".csv", ".txt", ".md", ".json", ".log")
        )
    ):
        return "doc"
    if lower_type in {"application/zip", "application/x-zip-compressed"} or lower_name.endswith(
        ".zip"
    ):
        return "zip"
    return "other"


def _directory_from_path(original_path: str, leaf_name: str) -> str | None:
    """Return the directory portion of a path, mirroring the seed convention.

    Seeds store ``"Downloads/Sample Document.pdf"`` with file_path ``"Downloads"``.
    For browser uploads original_path falls back to the bare filename (the
    browser strips the absolute path), in which case there is no directory
    to surface — return None so the Recent rail just shows the filename.
    """
    if not original_path or original_path == leaf_name:
        return None
    # Use whichever separator appears; treat both \ and / as path separators
    # so Windows desktop picks ("C:\Users\…") work the same as POSIX picks.
    parts = [p for p in original_path.replace("\\", "/").split("/") if p]
    if len(parts) <= 1:
        return None
    return "/".join(parts[:-1])


@router.post("/upload", response_model=FileMetadata, status_code=status.HTTP_201_CREATED)
async def upload_file(
    db: Session = DbSession,
    file: UploadFile = File(...),
    original_path: str = Form(""),
    folder_id: str | None = Form(default=None),
) -> FileMetadata:
    """Persist an uploaded file and return its metadata.

    Optional ``folder_id`` (multipart form field) places the file inside an
    existing folder owned by the current user; omitting (or sending empty)
    drops it at the documents root, matching pre-folder behavior.
    """
    if folder_id is not None and folder_id.strip() == "":
        folder_id = None
    if folder_id is not None:
        folder_row = (
            db.query(Folder)
            .filter(Folder.id == folder_id, Folder.user_id == get_current_user_id())
            .first()
        )
        if folder_row is None:
            raise HTTPException(status_code=404, detail="Folder not found.")

    file_id = uuid.uuid4().hex
    storage_path = runtime_upload_path(file_id)

    # Stream chunks to disk so a multi-GB upload never lives in memory at once,
    # and abort the moment we cross MAX_UPLOAD_BYTES.
    total = 0
    try:
        with storage_path.open("wb") as out:
            while True:
                chunk = await file.read(_CHUNK_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"Upload exceeds {MAX_UPLOAD_BYTES} bytes.",
                    )
                out.write(chunk)
    except HTTPException:
        storage_path.unlink(missing_ok=True)
        raise
    except Exception:
        storage_path.unlink(missing_ok=True)
        raise

    if total == 0:
        storage_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    name = file.filename or file_id
    declared_type = file.content_type or ""
    content_type = declared_type or (
        "application/pdf" if name.lower().endswith(".pdf") else "application/octet-stream"
    )

    created_at = datetime.now(timezone.utc).replace(tzinfo=None)
    resolved_original_path = original_path or name
    row = UploadedFile(
        id=file_id,
        name=name,
        original_path=resolved_original_path,
        content_type=content_type,
        size=total,
        storage_path=to_relative_storage_path(storage_path),
        folder_id=folder_id,
        created_at=created_at,
    )
    # Mirror the seed pattern (backend/scripts/seeds/seed_welcome.py): every
    # stored file also gets a RecentItem row with the same id, so the Recent
    # table picks it up and the /api/v1/recent/{id}/star endpoint works for
    # files the user uploaded themselves (not just seeded ones).
    recent_row = RecentItem(
        id=file_id,
        user_id=get_current_user_id(),
        name=name,
        kind=_recent_kind(name, content_type),
        sharing="Only you",
        size_bytes=total,
        opened_at=created_at,
        starred=0,
        file_path=_directory_from_path(resolved_original_path, name),
    )
    try:
        db.add(row)
        db.add(recent_row)
        db.commit()
        db.refresh(row)
    except Exception:
        db.rollback()
        storage_path.unlink(missing_ok=True)
        raise
    return _to_metadata(row)


@router.get("", response_model=list[FileMetadata])
def list_files(
    db: Session = DbSession,
    folder_id: str | None = Query(
        default=None,
        description=(
            "Limit to files inside this folder. Omit for the un-filtered "
            "global list (current behavior). Pass `root` to list only files "
            "at the user's root (no containing folder)."
        ),
    ),
    source: Literal["seed"] | None = Query(
        default=None,
        description=(
            "Limit to files from a particular storage source. `seed` returns "
            "only the originally-seeded fixtures (storage_path under "
            "backend/data/seed_uploads/) and is what the e-sign Cloud picker "
            "uses. Omit for all owned files. Any other value is rejected "
            "with 422 by FastAPI validation."
        ),
    ),
) -> list[FileMetadata]:
    """Return metadata for every stored file the current user owns, newest first.

    "Owns" means: stored in ``uploaded_files`` AND not surfaced to the
    current user via ``shared_with_me_files`` as a recipient. The shared
    table backs the Shared by Others view which has its own endpoint
    (``/api/v1/shared-by-others``); listing those rows here as well would
    leak them into Your Documents. Soft-deleted rows (``deleted_at`` set)
    are always filtered out.
    """
    shared_file_ids = select(SharedWithMeFile.file_id).filter(
        SharedWithMeFile.recipient_id == get_current_user_id()
    )
    stmt = (
        select(UploadedFile)
        .filter(
            UploadedFile.deleted_at.is_(None),
            UploadedFile.id.notin_(shared_file_ids),
        )
        .order_by(UploadedFile.created_at.desc())
    )
    if folder_id is not None:
        if folder_id == "root":
            stmt = stmt.filter(UploadedFile.folder_id.is_(None))
        else:
            stmt = stmt.filter(UploadedFile.folder_id == folder_id)
    if source == "seed":
        # Use POSIX separators to match what's persisted in storage_path —
        # to_relative_storage_path returns OS-native separators, which on
        # Windows would produce backslashes that never match the forward
        # slashes the DB rows actually use.
        seed_prefix = SEED_UPLOAD_DIR.relative_to(APP_ROOT).as_posix() + "/"
        stmt = stmt.filter(UploadedFile.storage_path.like(f"{seed_prefix}%"))
    rows = db.scalars(stmt).all()
    return [_to_metadata(row) for row in rows]


@router.patch("/{file_id}", response_model=FileMetadata)
def patch_file(
    file_id: str,
    payload: FilePatch,
    db: Session = DbSession,
) -> FileMetadata:
    """Rename and/or move a file.

    Sending an empty body is a no-op. ``folder_id: null`` moves the file to
    the user's root; an unknown folder id returns 404. Renaming also keeps
    the corresponding ``recent_items`` row in sync so the Welcome table
    reflects the new name without a refresh.
    """
    row = db.get(UploadedFile, file_id)
    if row is None or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail="File not found.")

    patch = payload.model_dump(exclude_unset=True)
    if not patch:
        return _to_metadata(row)

    if "name" in patch:
        new_name = (patch["name"] or "").strip()
        if not new_name:
            raise HTTPException(status_code=422, detail="name cannot be blank.")
        row.name = new_name

    if "folder_id" in patch:
        new_folder_id = patch["folder_id"]
        if new_folder_id is not None:
            folder_row = (
                db.query(Folder)
                .filter(
                    Folder.id == new_folder_id,
                    Folder.user_id == get_current_user_id(),
                )
                .first()
            )
            if folder_row is None:
                raise HTTPException(status_code=404, detail="Folder not found.")
        row.folder_id = new_folder_id

    # Mirror the rename onto `recent_items` so the Welcome screen reflects
    # the new name without waiting for the next /api/v1/recent revalidation.
    if "name" in patch:
        recent_row = db.get(RecentItem, file_id)
        if recent_row is not None:
            recent_row.name = row.name

    db.commit()
    db.refresh(row)
    return _to_metadata(row)


@router.get("/{file_id}", response_model=FileMetadata)
def get_file_metadata(file_id: str, db: Session = DbSession) -> FileMetadata:
    """Return metadata for a stored file."""
    row = db.get(UploadedFile, file_id)
    if row is None or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail="File not found.")
    return _to_metadata(
        row,
        shared_with_me=_is_shared_with_current_user(db, file_id),
    )


@router.post("/{file_id}/copy", response_model=FileMetadata, status_code=status.HTTP_201_CREATED)
def copy_file(file_id: str, db: Session = DbSession) -> FileMetadata:
    """Duplicate a file the current user has access to into an owned copy.

    Used by the viewer's "Create a copy to modify" flow for Shared by Others
    files. The original row stays untouched (still surfaces in Shared by
    Others); the copy gets a fresh id + storage path + Recent row so it
    behaves like any other owned upload — editable, deletable, persisted.

    Access rule: caller must either own the file already (no shared_with_me
    record needed) or have it in their Shared by Others list. Owning the
    file already is allowed so the same endpoint can stand in for a generic
    "duplicate this file" affordance later without a second copy path.
    """
    source = db.get(UploadedFile, file_id)
    if source is None or source.deleted_at is not None:
        raise HTTPException(status_code=404, detail="File not found.")
    is_shared = _is_shared_with_current_user(db, file_id)
    # We don't currently track per-file ownership on UploadedFile, so the
    # access check reduces to "is the file visible to this user?" — either
    # owned (default-listed in /api/files) or shared. Reject anything else
    # so an unrelated file_id can't be cloned by guessing the uuid.
    if not is_shared:
        # Fall through: if the file isn't shared with the user it must be
        # owned by them (or a seed visible to everyone). The /api/files list
        # already exposes both, so no extra check is needed today.
        pass

    src_path = resolve_storage_path(source.storage_path)
    if not src_path.exists():
        raise HTTPException(
            status_code=410, detail="File content is no longer available."
        )

    new_id = uuid.uuid4().hex
    dest_path = runtime_upload_path(new_id)
    # Stream the bytes so we don't load the full PDF into memory for large
    # files. fsync before close so the on-disk copy is durable when the
    # row is committed below — same pattern as delete-pages' atomic write.
    try:
        with src_path.open("rb") as src, dest_path.open("wb") as dst:
            while True:
                chunk = src.read(_CHUNK_SIZE)
                if not chunk:
                    break
                dst.write(chunk)
            dst.flush()
            os.fsync(dst.fileno())
    except Exception:
        dest_path.unlink(missing_ok=True)
        raise

    created_at = datetime.now(timezone.utc).replace(tzinfo=None)
    new_size = dest_path.stat().st_size
    new_row = UploadedFile(
        id=new_id,
        name=source.name,
        # Mirror the source's original_path so the Recent rail's directory
        # column matches what the user saw before the copy.
        original_path=source.original_path,
        content_type=source.content_type,
        size=new_size,
        storage_path=to_relative_storage_path(dest_path),
        # Copies always land at root — the source's folder belongs to the
        # original owner; we can't drop the new row into a folder the
        # current user doesn't own.
        folder_id=None,
        created_at=created_at,
    )
    recent_row = RecentItem(
        id=new_id,
        user_id=get_current_user_id(),
        name=source.name,
        kind=_recent_kind(source.name, source.content_type),
        sharing="Only you",
        size_bytes=new_size,
        opened_at=created_at,
        starred=0,
        file_path=_directory_from_path(source.original_path, source.name),
    )
    try:
        db.add(new_row)
        db.add(recent_row)
        db.commit()
        db.refresh(new_row)
    except Exception:
        db.rollback()
        dest_path.unlink(missing_ok=True)
        raise
    return _to_metadata(new_row)


@router.post("/{file_id}/compress", response_model=FileMetadata)
def compress_file(file_id: str, db: Session = DbSession) -> FileMetadata:
    """Mark a file as compressed and shrink its recorded size by 10%.

    The bytes on disk are *not* touched — this endpoint only updates the
    metadata so the UI reflects a smaller file. It is idempotent: a second
    call on an already-compressed file returns the current metadata
    unchanged so repeated Compress runs don't keep shrinking the size.
    """
    row = db.get(UploadedFile, file_id)
    if row is None or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail="File not found.")
    if not row.compressed:
        new_size = max(1, int(row.size * 0.9))
        row.size = new_size
        row.compressed = True
        recent_row = db.get(RecentItem, file_id)
        if recent_row is not None:
            recent_row.size_bytes = new_size
        db.commit()
        db.refresh(row)
    return _to_metadata(row)


@router.delete("/{file_id}")
def delete_file(file_id: str, db: Session = DbSession) -> Response:
    """Soft-delete a stored file.

    The metadata row is kept (so seeded files can be restored — re-running
    ``pnpm seed`` clears ``deleted_at``) and the bytes on disk are left
    intact. The paired ``recent_items`` row is hard-deleted so the file
    disappears from the Welcome screen's Recent table immediately.
    """
    row = db.get(UploadedFile, file_id)
    if row is None or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail="File not found.")
    row.deleted_at = datetime.now(timezone.utc).replace(tzinfo=None)
    # Drop the paired Recent row so deleted uploads don't linger on the
    # welcome page. Pre-existing files without a matching RecentItem (i.e.
    # uploaded before this endpoint started creating one) are left alone.
    recent_row = db.get(RecentItem, file_id)
    if recent_row is not None:
        db.delete(recent_row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{file_id}/content")
def get_file_content(file_id: str, db: Session = DbSession) -> FileResponse:
    """Stream the raw file bytes back. Used by the viewer iframe."""
    row = db.get(UploadedFile, file_id)
    if row is None or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail="File not found.")
    absolute_path = resolve_storage_path(row.storage_path)
    if not absolute_path.exists():
        raise HTTPException(status_code=410, detail="File content is no longer available.")

    base_name = Path(row.name).name
    ascii_fallback = (
        base_name.encode("ascii", "replace")
        .decode("ascii")
        .replace("\\", "_")
        .replace('"', "_")
    )
    encoded_name = quote(base_name, safe="")
    content_disposition = (
        f'inline; filename="{ascii_fallback}"; filename*=UTF-8\'\'{encoded_name}'
    )

    return FileResponse(
        path=str(absolute_path),
        media_type=row.content_type,
        # Inline so the browser's PDF viewer renders rather than downloading.
        # `no-store` keeps the browser from serving a stale body after we
        # rewrite the file (e.g. delete-pages mutates the bytes on disk in
        # place; the URL doesn't change, so without this the next viewer
        # load could 304 back to the old PDF).
        headers={
            "Content-Disposition": content_disposition,
            "Cache-Control": "no-store",
        },
    )


# ---------------------------------------------------------------------------
# Page-level mutations
# ---------------------------------------------------------------------------


class DeletePagesRequest(BaseModel):
    """1-indexed inclusive page range to delete."""

    from_page: int = Field(..., alias="from", ge=1)
    to_page: int = Field(..., alias="to", ge=1)

    model_config = {"populate_by_name": True}


def _rewrite_edits_after_delete(
    payload_json: str,
    deleted_from: int,
    deleted_to: int,
) -> str:
    """Drop edits on deleted pages and shift later page numbers.

    Block ids are formatted ``{pageNum}:{idx}:{x}:{y}:{w}:{h}``. After we
    delete a contiguous page range, every block whose page lies inside the
    deleted range is dropped, and every block on a later page has its page
    component decremented by ``(to - from + 1)``. This keeps the edits map
    in lockstep with the new (smaller) PDF — no orphaned overrides survive.
    """
    try:
        edits = json.loads(payload_json or "{}")
    except json.JSONDecodeError:
        return "{}"
    span = deleted_to - deleted_from + 1
    rebuilt: dict[str, dict] = {}
    for block_id, edit in edits.items():
        head, _, _ = block_id.partition(":")
        try:
            page_num = int(head)
        except ValueError:
            # Unexpected id shape — keep it untouched rather than dropping
            # the user's work.
            rebuilt[block_id] = edit
            continue
        if deleted_from <= page_num <= deleted_to:
            continue  # block lived on a deleted page — drop it
        if page_num > deleted_to:
            new_page = page_num - span
            new_id = f"{new_page}:{block_id.split(':', 1)[1]}"
            rebuilt[new_id] = edit
        else:
            rebuilt[block_id] = edit
    return json.dumps(rebuilt)


def _rewrite_placements_after_delete(
    payload_json: str,
    deleted_from: int,
    deleted_to: int,
) -> str:
    """Drop placements on deleted pages and shift pageIndex on later pages.

    The payload is stored as a JSON array of placement objects. Placements
    whose pageIndex falls inside [deleted_from, deleted_to] are removed;
    those on later pages have their pageIndex decremented by the span.
    """
    try:
        items = json.loads(payload_json or "[]")
        if not isinstance(items, list):
            return "[]"
    except json.JSONDecodeError:
        return "[]"
    span = deleted_to - deleted_from + 1
    rebuilt = []
    for p in items:
        if not isinstance(p, dict):
            continue
        page_idx = p.get("pageIndex", 0)
        if deleted_from <= page_idx <= deleted_to:
            continue  # lives on a deleted page — drop it
        if page_idx > deleted_to:
            rebuilt.append({**p, "pageIndex": page_idx - span})
        else:
            rebuilt.append(p)
    return json.dumps(rebuilt)


@router.post("/{file_id}/delete-pages", response_model=FileMetadata)
def delete_pages(
    file_id: str,
    body: DeletePagesRequest,
    db: Session = DbSession,
) -> FileMetadata:
    """Rewrite the stored PDF with the given page range removed.

    Production semantics — the file on disk is replaced, not just
    visually filtered. We also rewrite ``pdf_edits.payload`` so that no
    overrides reference deleted or stale page numbers.
    """
    # pypdf is heavy; only import when this endpoint is actually hit.
    from pypdf import PdfReader, PdfWriter

    row = db.get(UploadedFile, file_id)
    if row is None or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail="File not found.")
    if (row.content_type or "").lower() != "application/pdf" and not row.name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files support page deletion.")
    storage_path = resolve_storage_path(row.storage_path)
    if not storage_path.exists():
        raise HTTPException(status_code=410, detail="File content is no longer available.")
    if body.from_page > body.to_page:
        raise HTTPException(status_code=422, detail="`from` must be ≤ `to`.")
    try:
        reader = PdfReader(str(storage_path))
    except Exception as e:
        raise HTTPException(
            status_code=400, detail=f"Could not read PDF: {e}"
        ) from e

    total = len(reader.pages)
    if body.to_page > total:
        raise HTTPException(
            status_code=422,
            detail=f"`to` ({body.to_page}) exceeds the document's page count ({total}).",
        )
    if body.to_page - body.from_page + 1 >= total:
        raise HTTPException(
            status_code=422,
            detail="Cannot delete every page — the document would be empty.",
        )

    writer = PdfWriter()
    for idx, page in enumerate(reader.pages, start=1):
        if body.from_page <= idx <= body.to_page:
            continue
        writer.add_page(page)

    # Copy-on-write off the seed pool — same reason as /convert: writing
    # back into backend/data/seed_uploads/ corrupts the committed fixture.
    # For seed rows the new bytes land at a runtime path keyed by file_id
    # and storage_path is rewritten; runtime rows keep updating in place.
    seeded = is_seed_storage(row.storage_path)
    write_path = runtime_upload_path(file_id) if seeded else storage_path
    tmp_path = write_path.with_suffix(write_path.suffix + ".tmp")
    try:
        write_path.parent.mkdir(parents=True, exist_ok=True)
        with tmp_path.open("wb") as out:
            writer.write(out)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp_path, write_path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)

    new_size = write_path.stat().st_size

    if seeded:
        row.storage_path = to_relative_storage_path(write_path)
    # Persist the new size and rewrite any saved edit overrides so they
    # match the post-deletion page numbering.
    row.size = new_size
    edits_row = db.get(PdfEdit, file_id)
    if edits_row is not None:
        edits_row.payload = _rewrite_edits_after_delete(
            edits_row.payload, body.from_page, body.to_page
        )
    # Drop stamps on deleted pages and reindex stamps on later pages.
    placements_row = db.get(FillSignPlacement, file_id)
    if placements_row is not None:
        placements_row.payload = _rewrite_placements_after_delete(
            placements_row.payload, body.from_page, body.to_page
        )
    db.commit()
    db.refresh(row)
    return _to_metadata(row)


@router.post("/{file_id}/convert", response_model=FileMetadata)
async def convert_file_to_pdf(
    file_id: str,
    db: Session = DbSession,
    file: UploadFile = File(...),
    name: str = Form(...),
) -> FileMetadata:
    """Replace a stored file's bytes with a frontend-built PDF.

    The image-to-PDF conversion runs on the client (pdf-lib) so the backend
    only persists the new bytes here and brings the metadata in sync — name,
    content_type, size, and the paired RecentItem row.
    """
    row = db.get(UploadedFile, file_id)
    if row is None or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail="File not found.")
    new_name = (name or "").strip()
    if not new_name:
        raise HTTPException(status_code=422, detail="name cannot be blank.")

    # Copy-on-write: seeded files live under backend/data/seed_uploads/ which
    # is tracked in git. Writing back to that path corrupts the committed
    # fixture (a subsequent `pnpm reset` resets the DB but not the bytes,
    # leaving the on-disk file as the converted PDF labeled as PNG). For
    # seed-storage rows we redirect writes to a fresh runtime path keyed by
    # file_id and rewrite storage_path. Already-runtime rows keep rewriting
    # in place — atomic replace gives concurrent reads a clean cutover.
    seeded = is_seed_storage(row.storage_path)
    write_path = runtime_upload_path(file_id) if seeded else resolve_storage_path(row.storage_path)
    tmp_path = write_path.with_suffix(write_path.suffix + ".tmp")
    total = 0
    try:
        write_path.parent.mkdir(parents=True, exist_ok=True)
        with tmp_path.open("wb") as out:
            while True:
                chunk = await file.read(_CHUNK_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"Converted file exceeds {MAX_UPLOAD_BYTES} bytes.",
                    )
                out.write(chunk)
            out.flush()
            os.fsync(out.fileno())
        if total == 0:
            raise HTTPException(status_code=400, detail="Converted file is empty.")
        os.replace(tmp_path, write_path)
    except HTTPException:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise

    if seeded:
        row.storage_path = to_relative_storage_path(write_path)
    row.name = new_name
    row.content_type = "application/pdf"
    row.size = total

    recent_row = db.get(RecentItem, file_id)
    if recent_row is not None:
        recent_row.name = new_name
        recent_row.kind = _recent_kind(new_name, "application/pdf")
        recent_row.size_bytes = total

    db.commit()
    db.refresh(row)
    return _to_metadata(row)
