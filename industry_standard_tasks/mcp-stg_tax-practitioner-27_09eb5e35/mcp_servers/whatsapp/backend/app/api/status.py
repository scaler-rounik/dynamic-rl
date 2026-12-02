"""Status (stories) feed endpoint.

Groups active status updates into the sections of the WhatsApp Status panel:
the owner's own ``my_status``, ``recent`` (contacts with unseen updates),
``viewed`` (contacts whose updates are all seen), and ``hidden`` (contacts whose
status updates the owner has muted).
"""

from __future__ import annotations

import base64
import binascii
import re
import secrets
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, cast

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.config import get_current_user_id, get_settings
from app.models import (
    Chat,
    Contact,
    Message,
    MessageStatusReply,
    MessageText,
    Status,
    StatusPrivacy,
    StatusView,
    User,
)
from app.schemas.whatsapp import (
    MyStatusSchema,
    StatusAuthorSchema,
    StatusCreate,
    StatusFeedSchema,
    StatusItemSchema,
    StatusMuteRequest,
    StatusPrivacyMode,
    StatusPrivacySchema,
    StatusPrivacyUpdate,
    StatusViewerSchema,
    StatusViewsSchema,
)

router = APIRouter(prefix="/v1", tags=["status"])

# User-published status media is written here and served back via
# GET /v1/status/media/{filename} (reachable through the frontend's /api proxy).
MEDIA_DIR = Path(__file__).resolve().parents[2] / "data" / "status_media"

_EXT_BY_MIME = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/quicktime": ".mov",
}


def _decode_media(data: str) -> tuple[bytes, Optional[str]]:
    """Decode a base64 data-URL (or raw base64) into bytes + its mime type."""
    mime: Optional[str] = None
    payload = data
    if data.startswith("data:"):
        header, _, payload = data.partition(",")
        m = re.match(r"data:([^;,]+)", header)
        if m:
            mime = m.group(1)
    try:
        return base64.b64decode(payload), mime
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Invalid media payload") from exc


def _initials(name: str) -> str:
    parts = [p for p in name.split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:1].upper()
    return (parts[0][:1] + parts[-1][:1]).upper()


def _to_item(s: Status, is_viewed: bool) -> StatusItemSchema:
    return StatusItemSchema(
        id=s.id,
        type=s.type,  # type: ignore[arg-type]
        text_content=s.text_content,
        media_url=s.media_url,
        media_mimetype=s.media_mimetype,
        media_duration_seconds=s.media_duration_seconds,
        thumbnail_url=s.thumbnail_url,
        background_color=s.background_color,
        font=s.font,
        caption=s.caption,
        created_at=s.created_at,
        expires_at=s.expires_at,
        is_viewed=is_viewed,
    )


@router.get("/status/feed", response_model=StatusFeedSchema)
def get_status_feed(db: Session = DbSession) -> StatusFeedSchema:
    owner_id = get_current_user_id()
    now = datetime.utcnow()

    owner = db.query(User).filter(User.id == owner_id).first()
    if owner is None:
        raise HTTPException(status_code=404, detail="Current user not found")

    # All active (non-expired) statuses.
    active = (
        db.query(Status)
        .filter(Status.expires_at > now)
        .order_by(Status.created_at.asc())
        .all()
    )

    # Statuses the owner has already viewed.
    status_ids = [s.id for s in active]
    viewed_ids: set[str] = set()
    if status_ids:
        rows = (
            db.query(StatusView.status_id)
            .filter(
                StatusView.status_id.in_(status_ids),
                StatusView.viewer_user_id == owner_id,
            )
            .all()
        )
        viewed_ids = {sid for (sid,) in rows}

    # Group statuses by their sender.
    by_sender: dict[str, list[Status]] = {}
    for s in active:
        by_sender.setdefault(s.sender_user_id, []).append(s)

    # Bulk-load the sender users and the owner's contacts (matched by jid) so we
    # can resolve display names, avatars, block + mute state without N+1 queries.
    users_by_id: dict[str, User] = {}
    sender_ids = [uid for uid in by_sender if uid != owner_id]
    if sender_ids:
        for sender in db.query(User).filter(User.id.in_(sender_ids)).all():
            users_by_id[sender.id] = sender

    contacts_by_jid: dict[str, Contact] = {}
    jids = [su.jid for su in users_by_id.values()]
    if jids:
        for c in (
            db.query(Contact)
            .filter(Contact.owner_user_id == owner_id, Contact.jid.in_(jids))
            .all()
        ):
            contacts_by_jid[c.jid] = c

    # ── My status ────────────────────────────────────────────────────────────
    mine = sorted(by_sender.get(owner_id, []), key=lambda s: s.created_at)
    mine_unviewed = sum(1 for s in mine if s.id not in viewed_ids)
    my_status = MyStatusSchema(
        user_id=owner_id,
        profile_picture_url=owner.profile_picture_url,
        avatar_initials=_initials(owner.push_name or "?"),
        has_status=len(mine) > 0,
        total_count=len(mine),
        unviewed_count=mine_unviewed,
        # Grey ring once I've opened all my own updates — same rule as authors.
        is_viewed=len(mine) > 0 and mine_unviewed == 0,
        latest_status_at=mine[-1].created_at if mine else None,
        statuses=[_to_item(s, s.id in viewed_ids) for s in mine],
    )

    # ── Other people's statuses ────────────────────────────────────────────────
    recent: list[StatusAuthorSchema] = []
    viewed: list[StatusAuthorSchema] = []
    hidden: list[StatusAuthorSchema] = []

    for uid, items in by_sender.items():
        if uid == owner_id:
            continue
        u = users_by_id.get(uid)
        if u is None:
            continue
        contact = contacts_by_jid.get(u.jid)
        if contact and contact.is_blocked:
            continue  # Blocked contacts' updates never surface.

        name = (
            (contact.saved_name or contact.push_name if contact else None)
            or u.push_name
            or u.phone_e164
            or u.jid
        )
        items_sorted = sorted(items, key=lambda s: s.created_at)
        unviewed_count = sum(1 for s in items_sorted if s.id not in viewed_ids)

        author = StatusAuthorSchema(
            user_id=uid,
            jid=u.jid,
            name=name,
            profile_picture_url=(
                contact.profile_picture_url
                if contact and contact.profile_picture_url
                else u.profile_picture_url
            ),
            avatar_initials=_initials(name),
            is_muted=bool(contact.status_muted) if contact else False,
            total_count=len(items_sorted),
            unviewed_count=unviewed_count,
            is_viewed=unviewed_count == 0,
            latest_status_at=items_sorted[-1].created_at,
            statuses=[_to_item(s, s.id in viewed_ids) for s in items_sorted],
        )

        if author.is_muted:
            hidden.append(author)
        elif author.is_viewed:
            viewed.append(author)
        else:
            recent.append(author)

    recent.sort(key=lambda a: a.latest_status_at, reverse=True)
    viewed.sort(key=lambda a: a.latest_status_at, reverse=True)
    hidden.sort(key=lambda a: a.latest_status_at, reverse=True)

    return StatusFeedSchema(
        my_status=my_status, recent=recent, viewed=viewed, hidden=hidden
    )


@router.get("/status/privacy", response_model=StatusPrivacySchema)
def get_status_privacy(db: Session = DbSession) -> StatusPrivacySchema:
    """Return who can see the owner's status updates (defaults if never set)."""
    owner_id = get_current_user_id()
    row = db.query(StatusPrivacy).filter(StatusPrivacy.owner_user_id == owner_id).first()
    if row is None:
        return StatusPrivacySchema()
    return StatusPrivacySchema(
        mode=cast(StatusPrivacyMode, row.mode),
        excluded_contact_ids=list(row.excluded_contact_ids or []),
        included_contact_ids=list(row.included_contact_ids or []),
    )


@router.put("/status/privacy", response_model=StatusPrivacySchema)
def update_status_privacy(
    payload: StatusPrivacyUpdate, db: Session = DbSession
) -> StatusPrivacySchema:
    """Replace the owner's status-privacy configuration (upsert)."""
    owner_id = get_current_user_id()
    row = db.query(StatusPrivacy).filter(StatusPrivacy.owner_user_id == owner_id).first()
    if row is None:
        row = StatusPrivacy(owner_user_id=owner_id)
        db.add(row)
    row.mode = payload.mode
    row.excluded_contact_ids = list(payload.excluded_contact_ids)
    row.included_contact_ids = list(payload.included_contact_ids)
    db.commit()
    return StatusPrivacySchema(
        mode=cast(StatusPrivacyMode, row.mode),
        excluded_contact_ids=list(row.excluded_contact_ids or []),
        included_contact_ids=list(row.included_contact_ids or []),
    )


@router.post("/status/mute", status_code=204)
def mute_status_author(payload: StatusMuteRequest, db: Session = DbSession) -> Response:
    """Hide/unhide a contact's status updates (sets contacts.status_muted).

    Resolves the contact from the status author's user id via their jid.
    """
    owner_id = get_current_user_id()
    author = db.query(User).filter(User.id == payload.user_id).first()
    if author is None:
        raise HTTPException(status_code=404, detail="Status author not found")

    contact = (
        db.query(Contact)
        .filter(Contact.owner_user_id == owner_id, Contact.jid == author.jid)
        .first()
    )
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")

    contact.status_muted = payload.muted
    db.commit()
    return Response(status_code=204)


class StatusReplyRequest(BaseModel):
    """POST /status/reply — send a 1:1 text reply to a status author."""

    user_id: str
    text: str = Field(min_length=1, max_length=8000)
    # The status (story) being replied to — snapshotted onto the message so the
    # chat bubble renders the "{author} · Status" quote. Optional for backwards
    # compatibility, but the viewer always sends it.
    status_id: Optional[str] = None


class StatusReplyResponse(BaseModel):
    chat_id: str


@router.post("/status/reply", response_model=StatusReplyResponse, status_code=201)
def reply_to_status(
    payload: StatusReplyRequest, db: Session = DbSession
) -> StatusReplyResponse:
    """Reply to a contact's status: find (or create) the owner's 1:1 chat with
    the status author and append an outbound text message. The chat's
    last_activity_at moves it to the top of the chat list."""
    owner_id = get_current_user_id()
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="text required")

    author = db.query(User).filter(User.id == payload.user_id).first()
    if author is None:
        raise HTTPException(status_code=404, detail="Status author not found")

    contact = (
        db.query(Contact)
        .filter(Contact.owner_user_id == owner_id, Contact.jid == author.jid)
        .first()
    )

    now = datetime.utcnow()
    # Find the existing 1:1 chat (by contact, else by jid), or create one.
    chat_q = db.query(Chat).filter(
        Chat.owner_user_id == owner_id, Chat.type == "individual"
    )
    chat = (
        chat_q.filter(Chat.contact_id == contact.id).first()
        if contact is not None
        else chat_q.filter(Chat.jid == author.jid).first()
    )
    if chat is None:
        chat = Chat(
            id=f"chat_status_{secrets.token_hex(6)}",
            owner_user_id=owner_id,
            jid=author.jid,
            type="individual",
            title=author.push_name,
            contact_id=contact.id if contact is not None else None,
            last_activity_at=now,
        )
        db.add(chat)
        db.flush()

    me = db.query(User).filter(User.id == owner_id).first()
    if me is None:
        raise HTTPException(status_code=404, detail="Current user not found")
    msg = Message(
        id=f"m_{secrets.token_hex(8)}",
        chat_id=chat.id,
        sender_jid=me.jid,
        from_me=True,
        timestamp=now,
        type="text",
        status=4,  # READ — clone has no real ACK pipeline.
    )
    db.add(msg)
    db.flush()
    db.add(MessageText(message_id=msg.id, body=text))

    # Snapshot the quoted status onto the reply message so the chat bubble can
    # render the "{author} · Status" quote (photo thumbnail / text). Snapshot
    # rather than reference so the quote survives the status expiring.
    if payload.status_id:
        status = (
            db.query(Status)
            .filter(
                Status.id == payload.status_id,
                Status.sender_user_id == author.id,
            )
            .first()
        )
        if status is not None:
            author_label = (
                (contact.saved_name if contact is not None else None)
                or author.push_name
                or (author.jid.split("@")[0] if author.jid else "Unknown")
            )
            thumb = (
                (status.thumbnail_url or status.media_url)
                if status.type in ("image", "video")
                else None
            )
            snippet = (
                status.text_content
                if status.type == "text"
                else status.caption
            )
            db.add(
                MessageStatusReply(
                    message_id=msg.id,
                    status_id=status.id,
                    author_name=author_label,
                    status_type=status.type,
                    thumbnail_url=thumb,
                    status_text=snippet,
                )
            )

    chat.last_message_id = msg.id
    chat.last_message_preview = text[:200]
    chat.last_activity_at = now
    db.commit()
    return StatusReplyResponse(chat_id=chat.id)


@router.post("/status", response_model=StatusItemSchema, status_code=201)
def create_status(payload: StatusCreate, db: Session = DbSession) -> StatusItemSchema:
    """Publish a new status for the signed-in owner (24h expiry)."""
    owner_id = get_current_user_id()
    now = datetime.utcnow()
    sid = f"st_user_{uuid.uuid4().hex[:20]}"

    # Persist the owner's current status-privacy mode as the audience.
    privacy = (
        db.query(StatusPrivacy).filter(StatusPrivacy.owner_user_id == owner_id).first()
    )
    audience = privacy.mode if privacy else "my_contacts"

    is_text = payload.type == "text"
    media_url: Optional[str] = None
    mimetype = payload.media_mimetype

    if not is_text:
        if not payload.media_data:
            raise HTTPException(
                status_code=400, detail="media_data is required for image/video"
            )
        raw, parsed_mime = _decode_media(payload.media_data)
        mimetype = mimetype or parsed_mime
        ext = _EXT_BY_MIME.get(
            mimetype or "", ".jpg" if payload.type == "image" else ".mp4"
        )
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        filename = f"{sid}{ext}"
        (MEDIA_DIR / filename).write_bytes(raw)
        media_url = f"{get_settings().api_prefix}/v1/status/media/{filename}"

    status = Status(
        id=sid,
        sender_user_id=owner_id,
        type=payload.type,
        text_content=payload.text_content if is_text else None,
        media_url=media_url,
        media_mimetype=mimetype if not is_text else None,
        media_duration_seconds=payload.media_duration_seconds if not is_text else None,
        thumbnail_url=None,
        background_color=payload.background_color if is_text else None,
        font=payload.font if is_text else None,
        caption=payload.caption,
        created_at=now,
        expires_at=now + timedelta(hours=24),
        audience=audience,
    )
    db.add(status)
    db.commit()
    return _to_item(status, is_viewed=False)


class StatusFromMessagesRequest(BaseModel):
    # Cap the batch so one request can't enqueue an unbounded number of status
    # writes — 30 comfortably covers any real multi-select forward.
    message_ids: list[str] = Field(..., min_length=1, max_length=30)


@router.post(
    "/status/from-messages",
    response_model=list[StatusItemSchema],
    status_code=201,
)
def create_status_from_messages(
    payload: StatusFromMessagesRequest, db: Session = DbSession
) -> list[StatusItemSchema]:
    """Publish the owner's status from existing chat messages — the
    Forward → "My status" flow. A text message becomes a text status; an
    image/video message becomes a media status carrying its caption (the text
    below the photo). The status references the message's existing media URL
    (no re-upload), so it renders exactly like the source bubble. Non-postable
    types (documents, polls, etc.) are skipped. Returns the statuses created."""
    owner_id = get_current_user_id()
    now = datetime.utcnow()

    privacy = (
        db.query(StatusPrivacy).filter(StatusPrivacy.owner_user_id == owner_id).first()
    )
    audience = privacy.mode if privacy else "my_contacts"

    # Owner-scope the lookup (a message joins its chat) and preserve the
    # caller's order so a multi-select forward posts in the picked order.
    rows = (
        db.query(Message)
        .join(Chat, Message.chat_id == Chat.id)
        .filter(Message.id.in_(payload.message_ids), Chat.owner_user_id == owner_id)
        .all()
    )
    by_id = {m.id: m for m in rows}

    created: list[Status] = []
    for idx, mid in enumerate(payload.message_ids):
        msg = by_id.get(mid)
        if msg is None:
            continue
        # Never relay recalled ("deleted for everyone") content to a status.
        if msg.deleted_for_everyone:
            continue
        media = msg.media
        sid = f"st_user_{uuid.uuid4().hex[:20]}"
        # Stagger created_at by the request position so the feed (sorted by
        # created_at ASC) keeps the picked order — identical timestamps let an
        # equal-key sort reshuffle the batch. First-picked gets the earliest
        # stamp so it shows first in the viewer.
        item_created = now + timedelta(milliseconds=idx)
        item_expires = item_created + timedelta(hours=24)
        if media is not None and media.media_type in ("image", "video"):
            # View-once media is single-view by design — don't repost it as a
            # 24-hour status.
            if media.view_once:
                continue
            status = Status(
                id=sid,
                sender_user_id=owner_id,
                type=media.media_type,
                text_content=None,
                media_url=media.url,
                media_mimetype=media.mimetype,
                media_duration_seconds=(
                    media.seconds if media.media_type == "video" else None
                ),
                thumbnail_url=None,
                background_color=None,
                font=None,
                caption=media.caption,
                created_at=item_created,
                expires_at=item_expires,
                audience=audience,
            )
        elif msg.text is not None and msg.text.body.strip():
            status = Status(
                id=sid,
                sender_user_id=owner_id,
                type="text",
                text_content=msg.text.body,
                media_url=None,
                media_mimetype=None,
                media_duration_seconds=None,
                thumbnail_url=None,
                background_color=None,
                font=None,
                caption=None,
                created_at=item_created,
                expires_at=item_expires,
                audience=audience,
            )
        else:
            continue
        db.add(status)
        created.append(status)

    db.commit()
    return [_to_item(s, is_viewed=False) for s in created]


@router.delete("/status/{status_id}", status_code=204)
def delete_status(status_id: str, db: Session = DbSession) -> Response:
    """Delete one of the signed-in owner's own statuses (and its media + views)."""
    owner_id = get_current_user_id()
    status = db.query(Status).filter(Status.id == status_id).first()
    if status is None:
        raise HTTPException(status_code=404, detail=f"Status '{status_id}' not found")
    if status.sender_user_id != owner_id:
        raise HTTPException(status_code=403, detail="Not your status")

    db.query(StatusView).filter(StatusView.status_id == status_id).delete(
        synchronize_session=False
    )
    if status.media_url:
        fname = status.media_url.rsplit("/", 1)[-1]
        path = MEDIA_DIR / fname
        if fname and ".." not in fname and path.is_file():
            try:
                path.unlink()
            except OSError:
                pass
    db.delete(status)
    db.commit()
    return Response(status_code=204)


@router.get("/status/media/{filename}")
def get_status_media(filename: str) -> FileResponse:
    """Serve a published status media file by name."""
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=404, detail="Not found")
    path = MEDIA_DIR / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path)


@router.get("/status/{status_id}/views", response_model=StatusViewsSchema)
def list_status_views(status_id: str, db: Session = DbSession) -> StatusViewsSchema:
    """List who has viewed one of the owner's own statuses (most recent first)."""
    owner_id = get_current_user_id()
    status = db.query(Status).filter(Status.id == status_id).first()
    if status is None:
        raise HTTPException(status_code=404, detail=f"Status '{status_id}' not found")
    if status.sender_user_id != owner_id:
        raise HTTPException(status_code=403, detail="Not your status")

    rows = (
        db.query(StatusView)
        .filter(StatusView.status_id == status_id)
        .order_by(StatusView.viewed_at.desc())
        .all()
    )

    viewer_ids = [r.viewer_user_id for r in rows]
    users_by_id: dict[str, User] = {}
    if viewer_ids:
        for viewer in db.query(User).filter(User.id.in_(viewer_ids)).all():
            users_by_id[viewer.id] = viewer

    contacts_by_jid: dict[str, Contact] = {}
    jids = [u.jid for u in users_by_id.values()]
    if jids:
        for c in (
            db.query(Contact)
            .filter(Contact.owner_user_id == owner_id, Contact.jid.in_(jids))
            .all()
        ):
            contacts_by_jid[c.jid] = c

    viewers: list[StatusViewerSchema] = []
    for r in rows:
        # The owner's own view is tracked for the ring's viewed-state but must
        # never surface in the public "viewed by" list / count.
        if r.viewer_user_id == owner_id:
            continue
        u = users_by_id.get(r.viewer_user_id)
        if u is None:
            continue
        contact = contacts_by_jid.get(u.jid)
        name = (
            (contact.saved_name or contact.push_name if contact else None)
            or u.push_name
            or u.phone_e164
            or u.jid
        )
        picture = (
            contact.profile_picture_url
            if contact and contact.profile_picture_url
            else u.profile_picture_url
        )
        viewers.append(
            StatusViewerSchema(
                user_id=u.id,
                name=name,
                profile_picture_url=picture,
                avatar_initials=_initials(name),
                viewed_at=r.viewed_at,
            )
        )

    return StatusViewsSchema(count=len(viewers), viewers=viewers)


@router.post("/status/{status_id}/view", status_code=204)
def mark_status_viewed(status_id: str, db: Session = DbSession) -> Response:
    """Record that the signed-in owner has viewed a status (idempotent)."""
    owner_id = get_current_user_id()
    status = db.query(Status).filter(Status.id == status_id).first()
    if status is None:
        raise HTTPException(status_code=404, detail=f"Status '{status_id}' not found")

    # Record the owner's view (idempotent). Own statuses are tracked too so the
    # "My status" ring greys out once every update has been opened — the owner
    # is filtered back out of the public viewers list (see list_status_views).
    exists = (
        db.query(StatusView)
        .filter(
            StatusView.status_id == status_id,
            StatusView.viewer_user_id == owner_id,
        )
        .first()
    )
    if exists is None:
        db.add(StatusView(status_id=status_id, viewer_user_id=owner_id))
        db.commit()

    return Response(status_code=204)
