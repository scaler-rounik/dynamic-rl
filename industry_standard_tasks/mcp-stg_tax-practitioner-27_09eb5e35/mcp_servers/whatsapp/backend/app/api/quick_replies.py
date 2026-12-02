"""Quick reply endpoints — list / create / get / update / delete.

A quick reply is a keyboard shortcut for a frequently sent message: the signed-in
business owner types ``/<shortcut>`` in a chat to insert ``message_text``. Every
quick reply belongs to that owner (``settings.current_user_id``); all queries are
owner-scoped. The ``shortcut`` is unique per business (409 on conflict). Mirrors
the WhatsApp Business "Quick replies" tool.
"""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.config import get_current_user_id
from app.models import QuickReply
from app.schemas.whatsapp import QuickReplyCreate, QuickReplySchema, QuickReplyUpdate

router = APIRouter(prefix="/v1", tags=["quick-replies"])

_SHORTCUT_CONFLICT = "A quick reply with this shortcut already exists"


def _normalize_shortcut(value: str) -> str:
    """Trim and drop a single leading "/" — WhatsApp stores the shortcut without
    the trigger slash (you type "/" + shortcut in a chat to use it)."""
    return value.strip().lstrip("/").strip()


def _generate_id() -> str:
    return f"qr_{uuid.uuid4().hex[:16]}"


def _get_owned(db: Session, quick_reply_id: str, owner_id: str) -> QuickReply:
    qr = (
        db.query(QuickReply)
        .filter(
            QuickReply.id == quick_reply_id,
            QuickReply.owner_user_id == owner_id,
        )
        .first()
    )
    if qr is None:
        raise HTTPException(status_code=404, detail="Quick reply not found")
    return qr


def _shortcut_taken(
    db: Session, owner_id: str, shortcut: str, *, exclude_id: Optional[str] = None
) -> bool:
    q = db.query(QuickReply).filter(
        QuickReply.owner_user_id == owner_id, QuickReply.shortcut == shortcut
    )
    if exclude_id is not None:
        q = q.filter(QuickReply.id != exclude_id)
    return bool(db.query(q.exists()).scalar())


@router.get(
    "/quick-replies",
    response_model=list[QuickReplySchema],
    summary="List quick replies",
    response_description="The business's quick replies, newest first.",
)
def list_quick_replies(db: Session = DbSession) -> list[QuickReply]:
    """Return every quick reply owned by the signed-in business, newest first."""
    owner_id = get_current_user_id()
    return (
        db.query(QuickReply)
        .filter(QuickReply.owner_user_id == owner_id)
        .order_by(QuickReply.created_at.desc())
        .all()
    )


@router.post(
    "/quick-replies",
    response_model=QuickReplySchema,
    status_code=status.HTTP_201_CREATED,
    summary="Add a quick reply",
    response_description="The newly created quick reply.",
    responses={
        201: {"description": "Quick reply created."},
        409: {"description": "A quick reply with this shortcut already exists."},
        422: {"description": "Validation error — empty/over-long shortcut or message."},
    },
)
def create_quick_reply(payload: QuickReplyCreate, db: Session = DbSession) -> QuickReply:
    """Create a quick reply. Requires a ``shortcut`` (≤25 chars, unique per
    business) and a ``message_text`` (≤500 chars)."""
    owner_id = get_current_user_id()
    shortcut = _normalize_shortcut(payload.shortcut)
    if not shortcut:
        raise HTTPException(status_code=422, detail="shortcut required")
    if _shortcut_taken(db, owner_id, shortcut):
        raise HTTPException(status_code=409, detail=_SHORTCUT_CONFLICT)

    qr = QuickReply(
        id=_generate_id(),
        owner_user_id=owner_id,
        shortcut=shortcut,
        message_text=payload.message_text,
        media_attachment_url=payload.media_attachment_url,
        keyword_tags=payload.keyword_tags,
    )
    db.add(qr)
    db.commit()
    db.refresh(qr)
    return qr


@router.get(
    "/quick-replies/{quick_reply_id}",
    response_model=QuickReplySchema,
    summary="Get a quick reply",
    response_description="The requested quick reply.",
    responses={404: {"description": "No such quick reply for this business."}},
)
def get_quick_reply(quick_reply_id: str, db: Session = DbSession) -> QuickReply:
    """Fetch a single quick reply owned by the signed-in business."""
    return _get_owned(db, quick_reply_id, get_current_user_id())


@router.patch(
    "/quick-replies/{quick_reply_id}",
    response_model=QuickReplySchema,
    summary="Edit a quick reply",
    response_description="The updated quick reply.",
    responses={
        404: {"description": "No such quick reply for this business."},
        409: {"description": "Another quick reply already uses the new shortcut."},
        422: {"description": "Validation error on a supplied field."},
    },
)
def update_quick_reply(
    quick_reply_id: str, payload: QuickReplyUpdate, db: Session = DbSession
) -> QuickReply:
    """Partially update a quick reply. Only the supplied fields change."""
    owner_id = get_current_user_id()
    qr = _get_owned(db, quick_reply_id, owner_id)

    data = payload.model_dump(exclude_unset=True)
    if "shortcut" in data:
        shortcut = _normalize_shortcut(data["shortcut"])
        if not shortcut:
            raise HTTPException(status_code=422, detail="shortcut required")
        if shortcut != qr.shortcut and _shortcut_taken(
            db, owner_id, shortcut, exclude_id=quick_reply_id
        ):
            raise HTTPException(status_code=409, detail=_SHORTCUT_CONFLICT)
        qr.shortcut = shortcut
    if "message_text" in data:
        qr.message_text = data["message_text"]
    if "media_attachment_url" in data:
        qr.media_attachment_url = data["media_attachment_url"]
    if "keyword_tags" in data and data["keyword_tags"] is not None:
        qr.keyword_tags = data["keyword_tags"]

    db.commit()
    db.refresh(qr)
    return qr


@router.delete(
    "/quick-replies/{quick_reply_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a quick reply",
    response_description="Quick reply deleted; no content returned.",
    responses={404: {"description": "No such quick reply for this business."}},
)
def delete_quick_reply(quick_reply_id: str, db: Session = DbSession) -> Response:
    """Permanently remove a quick reply."""
    owner_id = get_current_user_id()
    qr = _get_owned(db, quick_reply_id, owner_id)
    db.delete(qr)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
