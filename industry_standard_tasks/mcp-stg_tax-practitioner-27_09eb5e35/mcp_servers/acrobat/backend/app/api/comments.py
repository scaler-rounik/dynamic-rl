"""Comments + replies endpoints, scoped to a single uploaded file."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models import Comment, UploadedFile, User
from app.schemas.comments import (
    CommentCreate,
    CommentListResponse,
    CommentSchema,
)
from app.services.current_user import get_current_user

router = APIRouter(prefix="/v1/files", tags=["comments"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _ensure_file_exists(db: Session, file_id: str) -> UploadedFile:
    """Reject 404s for missing or soft-deleted files, mirroring the
    convention used by every other file-scoped endpoint.
    """
    row = db.get(UploadedFile, file_id)
    if row is None or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail="File not found.")
    return row


def _to_schema(row: Comment, author: User) -> CommentSchema:
    return CommentSchema(
        id=row.id,
        file_id=row.file_id,
        parent_id=row.parent_id,
        author_id=row.author_id,
        author_name=author.name,
        author_email=author.email,
        text=row.text,
        created_at=row.created_at,
    )


@router.get("/{file_id}/comments", response_model=CommentListResponse)
def list_comments(file_id: str, db: Session = DbSession) -> CommentListResponse:
    """Every comment + reply for a file, oldest-first.

    The FE groups parents → replies by ``parent_id`` so threading is a
    pure client-side concern and we keep the SQL flat.
    """
    _ensure_file_exists(db, file_id)
    rows = (
        db.query(Comment, User)
        .join(User, Comment.author_id == User.id)
        .filter(Comment.file_id == file_id)
        .order_by(Comment.created_at.asc(), Comment.id.asc())
        .all()
    )
    return CommentListResponse(
        items=[_to_schema(comment, author) for comment, author in rows]
    )


@router.post(
    "/{file_id}/comments",
    response_model=CommentSchema,
    status_code=status.HTTP_201_CREATED,
)
def create_comment(
    file_id: str,
    body: CommentCreate,
    db: Session = DbSession,
) -> CommentSchema:
    """Create a top-level comment (when ``parent_id`` is null) or a reply.

    A reply's ``parent_id`` must reference an existing comment **on the
    same file**; cross-file replies are rejected with 422 to keep
    threads scoped to a single document. Replies-of-replies collapse to
    the same root: if ``parent_id`` itself points at a reply, we walk
    up to the root so the tree stays at most two levels deep (matching
    Acrobat's threaded layout).
    """
    _ensure_file_exists(db, file_id)
    user = get_current_user(db)

    parent_id: str | None = None
    if body.parent_id is not None:
        parent = db.get(Comment, body.parent_id)
        if parent is None:
            raise HTTPException(status_code=404, detail="Parent comment not found.")
        if parent.file_id != file_id:
            raise HTTPException(
                status_code=422,
                detail="Parent comment belongs to a different file.",
            )
        # Flatten replies-of-replies to the root so we never grow past two
        # levels — the panel only renders parent + replies, never grandchildren.
        parent_id = parent.parent_id or parent.id

    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="text cannot be blank.")

    row = Comment(
        id=uuid.uuid4().hex,
        file_id=file_id,
        parent_id=parent_id,
        author_id=user.id,
        text=text,
        created_at=_utcnow(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_schema(row, user)


@router.delete("/{file_id}/comments/{comment_id}")
def delete_comment(
    file_id: str,
    comment_id: str,
    db: Session = DbSession,
) -> Response:
    """Hard-delete a comment.

    Deletes only the author's own comments — comments on shared files
    can otherwise be authored by anyone with access to the file. The
    FK CASCADE on ``parent_id`` removes the whole reply subtree along
    with the parent.
    """
    user = get_current_user(db)
    row = db.get(Comment, comment_id)
    if row is None or row.file_id != file_id:
        raise HTTPException(status_code=404, detail="Comment not found.")
    if row.author_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own comments.",
        )
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
