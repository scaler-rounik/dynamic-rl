"""Business logic for the folders feature."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.file import UploadedFile
from app.models.folder import Folder
from app.schemas.folders import FolderCreate, FolderSchema, FolderUpdate
from app.services.current_user import get_current_user


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _scoped(db: Session, folder_id: str, user_id: str) -> Folder:
    """Load a folder scoped to its owner.

    Returns 404 (not 403) on visibility miss — same convention as the rest
    of the agreements/templates services so we don't leak which IDs exist
    across users.
    """
    row = (
        db.query(Folder)
        .filter(Folder.id == folder_id, Folder.user_id == user_id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Folder not found.")
    return row


def _to_schema(row: Folder) -> FolderSchema:
    return FolderSchema(
        id=row.id,
        user_id=row.user_id,
        name=row.name,
        parent_id=row.parent_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _validate_parent(db: Session, parent_id: str | None, user_id: str) -> None:
    """Reject parent ids that don't exist or aren't owned by the caller."""
    if parent_id is None:
        return
    parent = (
        db.query(Folder)
        .filter(Folder.id == parent_id, Folder.user_id == user_id)
        .first()
    )
    if parent is None:
        raise HTTPException(status_code=404, detail="Parent folder not found.")


def _descendant_ids(db: Session, folder_id: str, user_id: str) -> set[str]:
    """All ids in the subtree rooted at ``folder_id`` (inclusive).

    Walks the tree via repeated SELECTs; SQLite doesn't have recursive CTEs
    portably exposed through batch_alter so this is the simplest correct
    implementation. The trees are user-scale (tens to hundreds of folders),
    not millions, so the cost is negligible.
    """
    out: set[str] = {folder_id}
    frontier: list[str] = [folder_id]
    while frontier:
        rows = (
            db.query(Folder.id)
            .filter(Folder.user_id == user_id, Folder.parent_id.in_(frontier))
            .all()
        )
        next_frontier: list[str] = []
        for (child_id,) in rows:
            if child_id not in out:
                out.add(child_id)
                next_frontier.append(child_id)
        frontier = next_frontier
    return out


def list_folders(db: Session, parent_id: str | None) -> list[FolderSchema]:
    """List folders directly under ``parent_id`` (None = root).

    To list every folder regardless of depth, callers can iterate or we add
    a separate "tree" endpoint later. Today the FE only needs the immediate
    children for breadcrumb-style navigation.
    """
    user = get_current_user(db)
    rows = (
        db.query(Folder)
        .filter(Folder.user_id == user.id, Folder.parent_id == parent_id)
        .order_by(Folder.name.asc())
        .all()
    )
    return [_to_schema(row) for row in rows]


def list_all_folders(db: Session) -> list[FolderSchema]:
    """Every folder owned by the user — used to build the full tree FE-side."""
    user = get_current_user(db)
    rows = (
        db.query(Folder)
        .filter(Folder.user_id == user.id)
        .order_by(Folder.name.asc())
        .all()
    )
    return [_to_schema(row) for row in rows]


def create_folder(db: Session, payload: FolderCreate) -> FolderSchema:
    user = get_current_user(db)
    _validate_parent(db, payload.parent_id, user.id)

    now = _utcnow()
    folder = Folder(
        id=uuid.uuid4().hex,
        user_id=user.id,
        name=payload.name.strip(),
        parent_id=payload.parent_id,
        created_at=now,
        updated_at=now,
    )
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return _to_schema(folder)


def update_folder(
    db: Session, folder_id: str, payload: FolderUpdate
) -> FolderSchema:
    """Rename and/or move a folder.

    Cycle prevention: a folder can't become its own descendant (otherwise
    the tree breaks). We check by walking up from the proposed parent and
    rejecting if we ever hit ``folder_id``.
    """
    user = get_current_user(db)
    folder = _scoped(db, folder_id, user.id)

    patch = payload.model_dump(exclude_unset=True)
    if not patch:
        return _to_schema(folder)

    if "name" in patch:
        new_name = (patch["name"] or "").strip()
        if not new_name:
            raise HTTPException(status_code=422, detail="name cannot be blank.")
        folder.name = new_name

    if "parent_id" in patch:
        new_parent_id = patch["parent_id"]
        if new_parent_id == folder.id:
            raise HTTPException(
                status_code=422, detail="A folder cannot be its own parent."
            )
        _validate_parent(db, new_parent_id, user.id)
        # Cycle check — proposed new parent (or any of its ancestors) must
        # not equal this folder's id.
        cursor = new_parent_id
        while cursor is not None:
            if cursor == folder.id:
                raise HTTPException(
                    status_code=422,
                    detail="Cannot move a folder into one of its own descendants.",
                )
            ancestor = (
                db.query(Folder.parent_id)
                .filter(Folder.id == cursor, Folder.user_id == user.id)
                .first()
            )
            if ancestor is None:
                break
            cursor = ancestor[0]
        folder.parent_id = new_parent_id

    folder.updated_at = _utcnow()
    db.commit()
    db.refresh(folder)
    return _to_schema(folder)


def delete_folder(db: Session, folder_id: str) -> None:
    """Recursively delete a folder.

    Sub-folders cascade via the ORM relationship. Files inside the folder
    (and inside any descendants) have their ``folder_id`` set to NULL — the
    file rows themselves stay so the user doesn't lose their uploads.
    """
    user = get_current_user(db)
    folder = _scoped(db, folder_id, user.id)

    ids = _descendant_ids(db, folder.id, user.id)
    if ids:
        # Detach all contained files in one statement so the bulk-update is
        # cheap even for large subtrees.
        (
            db.query(UploadedFile)
            .filter(UploadedFile.folder_id.in_(ids))
            .update({UploadedFile.folder_id: None}, synchronize_session=False)
        )

    db.delete(folder)
    db.commit()
