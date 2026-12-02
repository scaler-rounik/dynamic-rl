"""Files shared with the current user (the Shared by others page)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models import SharedWithMeFile, UploadedFile, User
from app.schemas.shared_with_me import (
    RemoveSharedWithMeResponse,
    SharedWithMeFileSchema,
    SharedWithMeListResponse,
)
from app.services.current_user import get_current_user_id

router = APIRouter(prefix="/v1", tags=["shared-with-me"])


@router.get("/shared-by-others", response_model=SharedWithMeListResponse)
def list_shared_with_me(db: Session = DbSession) -> SharedWithMeListResponse:
    """Files other users have shared with the current user."""
    rows = (
        db.query(SharedWithMeFile, UploadedFile, User)
        .join(UploadedFile, SharedWithMeFile.file_id == UploadedFile.id)
        .join(User, SharedWithMeFile.sender_id == User.id)
        .filter(
            SharedWithMeFile.recipient_id == get_current_user_id(),
            UploadedFile.deleted_at.is_(None),
        )
        .order_by(SharedWithMeFile.shared_at.desc())
        .all()
    )
    return SharedWithMeListResponse(
        items=[
            SharedWithMeFileSchema(
                id=share.id,
                file_id=file.id,
                name=file.name,
                content_type=file.content_type,
                size=file.size,
                sender_id=sender.id,
                sender_name=sender.name,
                sharing=share.sharing,
                opened=share.opened,
                shared_at=share.shared_at,
            )
            for share, file, sender in rows
        ]
    )


@router.delete(
    "/shared-by-others/{share_id}",
    response_model=RemoveSharedWithMeResponse,
)
def remove_shared_with_me(
    share_id: str,
    db: Session = DbSession,
) -> RemoveSharedWithMeResponse:
    """Remove a "shared with me" link for the current user.

    Mirrors Acrobat's "Remove Link from Adobe's cloud storage" action: it
    drops the row from the recipient's Shared by others list. The underlying
    UploadedFile is left intact since other shares (or the sender's own
    storage) might still reference it.
    """
    share = (
        db.query(SharedWithMeFile)
        .filter(
            SharedWithMeFile.id == share_id,
            SharedWithMeFile.recipient_id == get_current_user_id(),
        )
        .first()
    )
    if share is None:
        raise HTTPException(status_code=404, detail="Shared file not found.")
    db.delete(share)
    db.commit()
    return RemoveSharedWithMeResponse(removed=share_id)
