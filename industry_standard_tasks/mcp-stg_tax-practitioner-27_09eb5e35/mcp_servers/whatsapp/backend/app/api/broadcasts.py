"""Business broadcast endpoints — audiences (broadcast lists) + campaigns.

An *audience* is a named list of recipient chats (`broadcast_lists` +
`broadcast_list_members`). A *broadcast* (campaign) fans one message out to every
recipient chat (each gets its own `from_me` message flagged `broadcast=True`) and
records a `broadcasts` row for the Broadcasts-tab history. Billing is **simulated**
— `estimated_cost` is computed from a fixed per-recipient rate, never charged.
Everything is owner-scoped to the signed-in business (``settings.current_user_id``).
"""

from __future__ import annotations

import base64
import re
import secrets
from datetime import datetime
from pathlib import Path as _Path
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.config import get_current_user_id
from app.models import (
    Broadcast,
    BroadcastList,
    BroadcastListLabel,
    BroadcastListMember,
    Chat,
    InteractiveMessage,
    Label,
    Message,
    MessageMedia,
    MessageText,
    User,
)
from app.schemas.whatsapp import (
    BroadcastAudienceCreate,
    BroadcastAudienceDetailSchema,
    BroadcastAudienceSchema,
    BroadcastAudienceUpdate,
    BroadcastButtonSchema,
    BroadcastCreate,
    BroadcastDetailSchema,
    BroadcastSchema,
)

router = APIRouter(prefix="/v1", tags=["broadcasts"])

# Simulated per-recipient broadcast rate, in *deci-paise* (tenths of a paise) so
# the ₹0.865/recipient rate WhatsApp surfaces in the composer stays exact integer
# arithmetic (no float drift between this and the frontend). Never actually charged.
_RATE_PER_RECIPIENT_DECIPAISE = 865  # ₹0.865 = 86.5 paise


def _estimated_cost_paise(recipients: int) -> int:
    """Cost in paise, round-half-up — matches the composer's Summary exactly."""
    return (recipients * _RATE_PER_RECIPIENT_DECIPAISE + 5) // 10


def _truncate_preview(text: str, *, limit: int = 200) -> str:
    one_line = " ".join(text.split())
    return one_line if len(one_line) <= limit else one_line[: limit - 1] + "…"


_DATA_URL_RE = re.compile(r"^data:([^;,]+)?(?:;[^,]*)?,(.*)$", re.DOTALL)


def _materialize_data_url(
    data_url: str, original_name: Optional[str]
) -> Optional[tuple[str, _Path]]:
    """If `data_url` is a `data:...;base64,...` URL, decode it and write the
    bytes under ``backend/uploads/``. Returns the new `/api/uploads/<name>`
    URL plus the on-disk path. Returns None when the input isn't a data URL
    (in which case the caller should use it as-is).

    Mirrors the pattern in ``chats.send_document`` so that broadcast doc
    attachments end up alongside regular doc uploads — the existing
    ``_render_pdf_first_page`` helper then generates the first-page preview
    PNG sibling, exposed back to the frontend via `attachment_preview_url`."""
    if not data_url.startswith("data:"):
        return None
    m = _DATA_URL_RE.match(data_url)
    if not m:
        raise HTTPException(status_code=422, detail="invalid data URL")
    raw_b64 = m.group(2) or ""
    try:
        raw_bytes = base64.b64decode(raw_b64, validate=False)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="invalid base64 attachment") from exc
    if not raw_bytes:
        raise HTTPException(status_code=422, detail="empty attachment")

    ext = ""
    if original_name and "." in original_name:
        candidate = "." + original_name.rsplit(".", 1)[1].lower()
        if candidate[1:].isalnum() and len(candidate) <= 9:
            ext = candidate

    from app.main import UPLOADS_DIR

    stored_name = f"{secrets.token_hex(12)}{ext}"
    stored_path = UPLOADS_DIR / stored_name
    stored_path.write_bytes(raw_bytes)

    if ext.lower() == ".pdf":
        # Lazily import the rendering helper from chats so we don't duplicate
        # the pypdfium2 wrapper (and skip if its optional dep is missing).
        try:
            from app.api.chats import _render_pdf_first_page

            _render_pdf_first_page(
                stored_path, UPLOADS_DIR / f"{stored_name}.preview.png"
            )
        except Exception:
            pass

    return (f"/api/uploads/{stored_name}", stored_path)


def _doc_meta_from_url(
    attachment_url: Optional[str], attachment_kind: Optional[str]
) -> dict[str, Optional[str | int]]:
    """Resolve the (preview_url, page_count, size, ext) tuple for a stored
    document attachment. Mirrors the on-the-fly derivation that
    ``chats._media_to_schema`` does — keeps the broadcast schema honest
    without adding new DB columns."""
    out: dict[str, Optional[str | int]] = {
        "attachment_preview_url": None,
        "attachment_page_count": None,
        "attachment_size": None,
        "attachment_ext": None,
    }
    if attachment_kind != "document" or not attachment_url:
        return out
    if "/uploads/" not in attachment_url:
        return out
    try:
        from app.api.chats import _pdf_page_count
        from app.main import UPLOADS_DIR

        filename = attachment_url.split("/uploads/", 1)[1]
        # Fence the candidate path INSIDE UPLOADS_DIR — a crafted attachment_url
        # like "/api/uploads/../../etc/passwd" would otherwise let us stat /
        # surface metadata for arbitrary server files. Resolve both sides and
        # ensure stored_path is a descendant before touching the filesystem.
        uploads_root = UPLOADS_DIR.resolve()
        stored_path = (uploads_root / filename).resolve()
        try:
            stored_path.relative_to(uploads_root)
        except ValueError:
            return out
        if not stored_path.exists():
            return out
        out["attachment_size"] = stored_path.stat().st_size
        if "." in filename:
            out["attachment_ext"] = filename.rsplit(".", 1)[1].upper()[:3]
        preview_path = (uploads_root / f"{filename}.preview.png").resolve()
        try:
            preview_path.relative_to(uploads_root)
        except ValueError:
            preview_path = None  # type: ignore[assignment]
        if preview_path is not None and preview_path.exists():
            out["attachment_preview_url"] = f"{attachment_url}.preview.png"
        ext_str = str(out["attachment_ext"] or "")
        if ext_str.upper() == "PDF":
            out["attachment_page_count"] = _pdf_page_count(stored_path)
    except Exception:
        pass
    return out


def _get_owned_list(db: Session, list_id: str, owner_id: str) -> BroadcastList:
    bl = (
        db.query(BroadcastList)
        .filter(BroadcastList.id == list_id, BroadcastList.owner_user_id == owner_id)
        .first()
    )
    if bl is None:
        raise HTTPException(status_code=404, detail="Broadcast audience not found")
    return bl


def _member_chat_ids(db: Session, list_id: str) -> list[str]:
    return [
        r[0]
        for r in db.query(BroadcastListMember.chat_id)
        .filter(BroadcastListMember.broadcast_list_id == list_id)
        .all()
    ]


def _reject_foreign_chats(db: Session, owner_id: str, chat_ids: list[str]) -> list[str]:
    cleaned = list(dict.fromkeys(chat_ids))
    owned = {
        r[0]
        for r in db.query(Chat.id)
        .filter(Chat.owner_user_id == owner_id, Chat.id.in_(cleaned))
        .all()
    }
    if any(cid not in owned for cid in cleaned):
        raise HTTPException(status_code=422, detail="Unknown recipient chat(s)")
    return cleaned


def _replace_members(db: Session, list_id: str, chat_ids: list[str]) -> None:
    db.query(BroadcastListMember).filter(
        BroadcastListMember.broadcast_list_id == list_id
    ).delete(synchronize_session=False)
    for cid in chat_ids:
        db.add(BroadcastListMember(broadcast_list_id=list_id, chat_id=cid))


def _audience_label_ids(db: Session, list_id: str) -> list[str]:
    """Label ids attached to a single audience — ordered for stable UI."""
    return [
        row[0]
        for row in db.query(BroadcastListLabel.label_id)
        .filter(BroadcastListLabel.broadcast_list_id == list_id)
        .order_by(BroadcastListLabel.assigned_at.asc())
        .all()
    ]


def _audience_detail(db: Session, bl: BroadcastList) -> BroadcastAudienceDetailSchema:
    members = _member_chat_ids(db, bl.id)
    last = (
        db.query(func.max(Broadcast.sent_at))
        .filter(Broadcast.broadcast_list_id == bl.id)
        .scalar()
    )
    return BroadcastAudienceDetailSchema(
        id=bl.id,
        name=bl.name,
        recipient_count=len(members),
        last_broadcast_at=last,
        created_at=bl.created_at,
        muted_until=bl.muted_until,
        archived=bool(bl.archived),
        recipient_chat_ids=members,
        label_ids=_audience_label_ids(db, bl.id),
    )


class StageDocumentRequest(BaseModel):
    """POST body for the broadcast-composer doc staging endpoint."""

    data_url: str = Field(
        description="`data:<mime>;base64,...` URL the composer reads from the picker."
    )
    filename: str = Field(min_length=1, description="Original file name (drives the extension).")


class StageDocumentResponse(BaseModel):
    """Materialized doc metadata used to render the live preview bubble."""

    attachment_url: str = Field(description="`/api/uploads/<stored>` URL for the staged doc.")
    attachment_preview_url: Optional[str] = Field(
        default=None, description="First-page preview PNG sibling (PDFs only)."
    )
    attachment_page_count: Optional[int] = Field(
        default=None, description="Page count for PDFs; null for other types."
    )
    attachment_size: Optional[int] = Field(default=None, description="Raw byte size on disk.")
    attachment_ext: Optional[str] = Field(
        default=None, description="Uppercased file extension (e.g. PDF)."
    )


@router.post(
    "/broadcasts/stage-document",
    response_model=StageDocumentResponse,
    summary="Stage a doc attachment for the broadcast composer",
    response_description=(
        "Persisted doc URL + first-page preview + metadata used to render the "
        "live preview bubble before the broadcast is sent."
    ),
)
def stage_document(payload: StageDocumentRequest) -> StageDocumentResponse:
    """Decode the composer's base64 data URL, persist the bytes under
    `backend/uploads/`, render the PDF first-page preview, and return the
    full metadata bundle. Lets the broadcast composer show a real doc card
    (preview thumbnail + pages • EXT • size) BEFORE the broadcast is sent —
    the same fields are re-derived at send-time so no extra state crosses
    the boundary."""
    materialized = _materialize_data_url(payload.data_url, payload.filename)
    if materialized is None:
        raise HTTPException(status_code=422, detail="data_url must be a base64 data URL")
    attachment_url, _ = materialized
    meta = _doc_meta_from_url(attachment_url, "document")
    return StageDocumentResponse(
        attachment_url=attachment_url,
        attachment_preview_url=meta["attachment_preview_url"],  # type: ignore[arg-type]
        attachment_page_count=meta["attachment_page_count"],  # type: ignore[arg-type]
        attachment_size=meta["attachment_size"],  # type: ignore[arg-type]
        attachment_ext=meta["attachment_ext"],  # type: ignore[arg-type]
    )


def _reply_to_text_for(db: Session, bc: Broadcast) -> Optional[str]:
    """Resolve the quoted-broadcast text snippet for `bc`. Null when this
    broadcast isn't a reply or the source row was deleted."""
    if not bc.reply_to_broadcast_id:
        return None
    src = (
        db.query(Broadcast.message_text)
        .filter(Broadcast.id == bc.reply_to_broadcast_id)
        .first()
    )
    return src[0] if src else None


def _to_broadcast_schema(db: Session, bc: Broadcast) -> BroadcastSchema:
    doc_meta = _doc_meta_from_url(bc.attachment_url, bc.attachment_kind)
    return BroadcastSchema(
        id=bc.id,
        audience_name=bc.audience_name,
        name=bc.name,
        message_text=bc.message_text,
        button=BroadcastButtonSchema(**bc.button_json) if bc.button_json else None,
        attachment_url=bc.attachment_url,
        attachment_kind=bc.attachment_kind,
        attachment_name=bc.attachment_name,
        attachment_preview_url=doc_meta["attachment_preview_url"],  # type: ignore[arg-type]
        attachment_page_count=doc_meta["attachment_page_count"],  # type: ignore[arg-type]
        attachment_size=doc_meta["attachment_size"],  # type: ignore[arg-type]
        attachment_ext=doc_meta["attachment_ext"],  # type: ignore[arg-type]
        broadcast_list_id=bc.broadcast_list_id,
        starred_at=bc.starred_at,
        reply_to_broadcast_id=bc.reply_to_broadcast_id,
        reply_to_text=_reply_to_text_for(db, bc),
        recipient_count=bc.recipient_count,
        estimated_cost=bc.estimated_cost,
        sent_at=bc.sent_at,
    )


# ── Audiences ────────────────────────────────────────────────────────────────


@router.get(
    "/broadcast-lists",
    response_model=list[BroadcastAudienceSchema],
    summary="List broadcast audiences",
    response_description="The business's audiences, newest first.",
)
def list_audiences(db: Session = DbSession) -> list[BroadcastAudienceSchema]:
    """Every audience with its recipient count and last-broadcast time."""
    owner_id = get_current_user_id()
    lists = (
        db.query(BroadcastList)
        .filter(BroadcastList.owner_user_id == owner_id)
        .order_by(BroadcastList.created_at.desc())
        .all()
    )
    ids = [bl.id for bl in lists]
    counts: dict[str, int] = {}
    last_by_list: dict[str, datetime] = {}
    labels_by_list: dict[str, list[str]] = {}
    if ids:
        counts = {
            row[0]: row[1]
            for row in db.query(BroadcastListMember.broadcast_list_id, func.count())
            .filter(BroadcastListMember.broadcast_list_id.in_(ids))
            .group_by(BroadcastListMember.broadcast_list_id)
            .all()
        }
        last_by_list = {
            row[0]: row[1]
            for row in db.query(Broadcast.broadcast_list_id, func.max(Broadcast.sent_at))
            .filter(Broadcast.broadcast_list_id.in_(ids))
            .group_by(Broadcast.broadcast_list_id)
            .all()
        }
        # One batched read for every label attachment, then bucket by audience.
        for row in (
            db.query(BroadcastListLabel.broadcast_list_id, BroadcastListLabel.label_id)
            .filter(BroadcastListLabel.broadcast_list_id.in_(ids))
            .order_by(BroadcastListLabel.assigned_at.asc())
            .all()
        ):
            labels_by_list.setdefault(row[0], []).append(row[1])
    return [
        BroadcastAudienceSchema(
            id=bl.id,
            name=bl.name,
            recipient_count=counts.get(bl.id, 0),
            last_broadcast_at=last_by_list.get(bl.id),
            created_at=bl.created_at,
            muted_until=bl.muted_until,
            archived=bool(bl.archived),
            label_ids=labels_by_list.get(bl.id, []),
        )
        for bl in lists
    ]


@router.post(
    "/broadcast-lists",
    response_model=BroadcastAudienceDetailSchema,
    status_code=status.HTTP_201_CREATED,
    summary="Create a broadcast audience",
    response_description="The newly created audience.",
    responses={
        201: {"description": "Audience created."},
        422: {"description": "Empty recipient list or an unknown recipient chat."},
    },
)
def create_audience(
    payload: BroadcastAudienceCreate, db: Session = DbSession
) -> BroadcastAudienceDetailSchema:
    """Create an audience from a set of recipient chats (name optional)."""
    owner_id = get_current_user_id()
    chat_ids = _reject_foreign_chats(db, owner_id, payload.recipient_chat_ids)
    name = (payload.name or "").strip() or "New audience"
    bl = BroadcastList(id=f"bl_{secrets.token_hex(8)}", owner_user_id=owner_id, name=name)
    db.add(bl)
    db.flush()
    _replace_members(db, bl.id, chat_ids)
    db.commit()
    db.refresh(bl)
    return _audience_detail(db, bl)


@router.get(
    "/broadcast-lists/{list_id}",
    response_model=BroadcastAudienceDetailSchema,
    summary="Get a broadcast audience",
    response_description="The audience with its recipient chat IDs.",
    responses={404: {"description": "No such audience for this business."}},
)
def get_audience(list_id: str, db: Session = DbSession) -> BroadcastAudienceDetailSchema:
    """Fetch one audience (including recipient chat IDs, for editing)."""
    bl = _get_owned_list(db, list_id, get_current_user_id())
    return _audience_detail(db, bl)


@router.patch(
    "/broadcast-lists/{list_id}",
    response_model=BroadcastAudienceDetailSchema,
    summary="Edit a broadcast audience",
    response_description="The updated audience.",
    responses={
        404: {"description": "No such audience for this business."},
        422: {"description": "Empty recipient list or an unknown recipient chat."},
    },
)
def update_audience(
    list_id: str, payload: BroadcastAudienceUpdate, db: Session = DbSession
) -> BroadcastAudienceDetailSchema:
    """Rename an audience and/or replace its recipient set."""
    owner_id = get_current_user_id()
    bl = _get_owned_list(db, list_id, owner_id)
    if payload.name is not None:
        new_name = payload.name.strip()
        if not new_name:
            raise HTTPException(status_code=422, detail="name required")
        bl.name = new_name
    if payload.recipient_chat_ids is not None:
        chat_ids = _reject_foreign_chats(db, owner_id, payload.recipient_chat_ids)
        _replace_members(db, bl.id, chat_ids)
    db.commit()
    db.refresh(bl)
    return _audience_detail(db, bl)


@router.delete(
    "/broadcast-lists/{list_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a broadcast audience",
    response_description="Audience deleted; no content returned.",
    responses={404: {"description": "No such audience for this business."}},
)
def delete_audience(list_id: str, db: Session = DbSession) -> Response:
    """Delete an audience (membership cascades; past campaigns are kept)."""
    owner_id = get_current_user_id()
    bl = _get_owned_list(db, list_id, owner_id)
    db.delete(bl)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ── Mute / unmute an audience ───────────────────────────────────────────────


class MuteAudienceRequest(BaseModel):
    """Payload for POST /broadcast-lists/{id}/mute. Mirrors the chat-mute
    contract: send a `duration` shortcut, an explicit `muted_until`, or
    omit both (= unmute)."""

    duration: Optional[Literal["8h", "1w", "always"]] = None
    muted_until: Optional[datetime] = None


@router.post(
    "/broadcast-lists/{list_id}/mute",
    response_model=BroadcastAudienceDetailSchema,
    summary="Mute / unmute a broadcast audience",
    response_description="The updated audience with muted_until set.",
    responses={404: {"description": "No such audience for this business."}},
)
def set_audience_mute(
    list_id: str, payload: MuteAudienceRequest, db: Session = DbSession
) -> BroadcastAudienceDetailSchema:
    """Mute or unmute the audience-conv notifications. Mirrors the existing
    per-chat ``/chats/{id}/mute`` semantics — `duration: "8h" | "1w" |
    "always"` shortcuts, an explicit `muted_until` ISO timestamp, or both
    null to clear."""
    from datetime import timedelta

    bl = _get_owned_list(db, list_id, get_current_user_id())
    if payload.duration == "8h":
        bl.muted_until = datetime.utcnow() + timedelta(hours=8)
    elif payload.duration == "1w":
        bl.muted_until = datetime.utcnow() + timedelta(weeks=1)
    elif payload.duration == "always":
        bl.muted_until = datetime(9999, 12, 31, 23, 59, 59)
    elif payload.muted_until is not None:
        bl.muted_until = payload.muted_until
    else:
        bl.muted_until = None
    db.commit()
    db.refresh(bl)
    return _audience_detail(db, bl)


class ArchiveAudienceRequest(BaseModel):
    """POST body for /broadcast-lists/{id}/archive — mirrors the chat-archive
    contract. ``archived: true`` moves the audience row into the chats
    sidebar's Archived section; ``false`` puts it back into the main list."""

    archived: bool = Field(description="Target archive state.")


@router.post(
    "/broadcast-lists/{list_id}/archive",
    response_model=BroadcastAudienceDetailSchema,
    summary="Archive / unarchive a broadcast audience",
    response_description="The updated audience with `archived` set.",
    responses={404: {"description": "No such audience for this business."}},
)
def set_audience_archived(
    list_id: str, payload: ArchiveAudienceRequest, db: Session = DbSession
) -> BroadcastAudienceDetailSchema:
    """Flip the audience's archived flag. Without this endpoint the
    chats-sidebar 'Archive chat' row on the audience-variant kebab POSTs
    to /chats/broadcast:<id>/archive (404) and the row never moves."""
    bl = _get_owned_list(db, list_id, get_current_user_id())
    bl.archived = bool(payload.archived)
    db.commit()
    db.refresh(bl)
    return _audience_detail(db, bl)


class SetAudienceLabelsRequest(BaseModel):
    """POST body for replacing an audience's label set."""

    label_ids: list[str] = Field(
        default_factory=list,
        description="Full set of label ids the audience should carry after this call.",
    )


@router.post(
    "/broadcast-lists/{list_id}/labels",
    response_model=BroadcastAudienceDetailSchema,
    summary="Set the labels attached to an audience",
    response_description="The updated audience with `label_ids` repopulated.",
    responses={
        404: {"description": "No such audience for this business."},
        422: {"description": "One or more label ids don't exist for this owner."},
    },
)
def set_audience_labels(
    list_id: str, payload: SetAudienceLabelsRequest, db: Session = DbSession
) -> BroadcastAudienceDetailSchema:
    """Replace the audience's label set with `label_ids`. Mirrors the
    chat-labels endpoint shape — caller sends the FULL set, server diffs."""
    owner_id = get_current_user_id()
    bl = _get_owned_list(db, list_id, owner_id)
    wanted = list(dict.fromkeys(payload.label_ids))
    if wanted:
        owned = {
            row[0]
            for row in db.query(Label.id)
            .filter(Label.owner_user_id == owner_id, Label.id.in_(wanted))
            .all()
        }
        unknown = [lid for lid in wanted if lid not in owned]
        if unknown:
            raise HTTPException(
                status_code=422,
                detail=f"Unknown label ids: {unknown}",
            )
    # Full replace — drop existing rows, re-insert the new set. Cheaper to
    # write than diffing for the typical 1–5 labels on an audience.
    db.query(BroadcastListLabel).filter(
        BroadcastListLabel.broadcast_list_id == bl.id
    ).delete(synchronize_session=False)
    for lid in wanted:
        db.add(BroadcastListLabel(broadcast_list_id=bl.id, label_id=lid))
    db.commit()
    db.refresh(bl)
    return _audience_detail(db, bl)


# ── Broadcasts (campaigns) ───────────────────────────────────────────────────


@router.get(
    "/broadcasts",
    response_model=list[BroadcastSchema],
    summary="List sent broadcasts",
    response_description="The business's sent broadcast campaigns, newest first.",
)
def list_broadcasts(db: Session = DbSession) -> list[BroadcastSchema]:
    """Every sent broadcast campaign (the Broadcasts tab), newest first."""
    owner_id = get_current_user_id()
    rows = (
        db.query(Broadcast)
        .filter(Broadcast.owner_user_id == owner_id)
        .order_by(Broadcast.sent_at.desc())
        .all()
    )
    return [_to_broadcast_schema(db, bc) for bc in rows]


@router.post(
    "/broadcasts",
    response_model=BroadcastSchema,
    status_code=status.HTTP_201_CREATED,
    summary="Send a broadcast",
    response_description="The sent broadcast campaign.",
    responses={
        201: {"description": "Broadcast sent to every recipient."},
        404: {"description": "No such audience for this business."},
        422: {"description": "Empty message, or the audience has no recipients."},
    },
)
def create_broadcast(payload: BroadcastCreate, db: Session = DbSession) -> BroadcastSchema:
    """Fan one message out to every recipient chat in the audience (each gets a
    ``from_me`` text message flagged ``broadcast=True``) and record the campaign.
    Billing is simulated: ``estimated_cost`` = recipients × a fixed rate."""
    owner_id = get_current_user_id()
    bl = _get_owned_list(db, payload.audience_id, owner_id)

    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="text required")

    member_ids = _member_chat_ids(db, bl.id)
    chats = (
        db.query(Chat)
        .filter(Chat.owner_user_id == owner_id, Chat.id.in_(member_ids))
        .all()
        if member_ids
        else []
    )
    if not chats:
        raise HTTPException(status_code=422, detail="audience has no recipients")

    me = db.query(User).filter(User.id == owner_id).first()
    now = datetime.utcnow()
    button_json: Optional[dict] = payload.button.model_dump() if payload.button else None
    has_attachment = bool(payload.attachment_url and payload.attachment_url.strip())
    # Quote-reply: validate the source broadcast belongs to this owner, then
    # build a per-chat lookup of its messages so each recipient's reply quotes
    # the right Message row in their own chat. Source can be in any audience.
    reply_src: Optional[Broadcast] = None
    reply_msgs_by_chat: dict[str, str] = {}
    if payload.reply_to_broadcast_id:
        reply_src = (
            db.query(Broadcast)
            .filter(
                Broadcast.id == payload.reply_to_broadcast_id,
                Broadcast.owner_user_id == owner_id,
            )
            .first()
        )
        if reply_src is None:
            raise HTTPException(status_code=404, detail="Source broadcast not found")
        reply_msgs_by_chat = {
            chat_id: msg_id
            for chat_id, msg_id in db.query(Message.chat_id, Message.id)
            .filter(Message.broadcast_id == reply_src.id)
            .all()
        }
    # Default `attachment_kind` to "image" for back-compat with older callers
    # that only set `attachment_url`.
    attachment_kind = (
        (payload.attachment_kind or "image") if has_attachment else None
    )
    # Persist any inbound `data:` URL to disk so per-recipient chats render
    # the full doc-card (with first-page preview) instead of a giant base64
    # blob. Falls back to using the URL verbatim when the caller already
    # supplied a hosted path. Use the raw uploaded bytes — image attachments
    # get the same treatment so chat history doesn't carry data URLs.
    attachment_url = payload.attachment_url if has_attachment else None
    if has_attachment and attachment_url and attachment_url.startswith("data:"):
        materialized = _materialize_data_url(attachment_url, payload.attachment_name)
        if materialized is not None:
            attachment_url, _ = materialized
    # Per-recipient message type — drives how the conversation view branches.
    # Document broadcasts also need a non-empty MessageText so the bubble shows
    # the doc chip and caption together, matching the per-chat document flow.
    if has_attachment and attachment_kind == "image":
        msg_type = "image"
    elif has_attachment and attachment_kind == "document":
        msg_type = "document"
    else:
        msg_type = "text"
    # Per-recipient preview text. Image- or doc-only with no caption shows a
    # sensible fallback in the chat list.
    if text:
        preview = _truncate_preview(text)
    elif attachment_kind == "image":
        preview = "Photo"
    elif attachment_kind == "document":
        preview = payload.attachment_name or "Document"
    else:
        preview = ""
    # Pre-allocate the new broadcast id so per-recipient messages can FK back
    # to it (lets future quote-replies find their source per-chat).
    new_bc_id = f"bc_{secrets.token_hex(8)}"
    for chat in chats:
        msg = Message(
            id=f"m_{secrets.token_hex(8)}",
            chat_id=chat.id,
            sender_jid=me.jid if me else None,
            from_me=True,
            timestamp=now,
            type=msg_type,
            status=4,
            broadcast=True,
            broadcast_id=new_bc_id,
            reply_to_message_id=reply_msgs_by_chat.get(chat.id),
        )
        db.add(msg)
        db.flush()
        if has_attachment and attachment_kind == "image":
            db.add(
                MessageMedia(
                    message_id=msg.id,
                    media_type="image",
                    url=attachment_url or "",
                    caption=text or None,
                )
            )
        elif has_attachment and attachment_kind == "document":
            db.add(
                MessageMedia(
                    message_id=msg.id,
                    media_type="document",
                    url=attachment_url or "",
                    file_name=payload.attachment_name,
                    caption=text or None,
                )
            )
        # The list_messages read path pulls bubble text from `MessageText.body`
        # (not `MessageMedia.caption`) — mirror the regular image/doc send path
        # and persist the broadcast text as a MessageText row so per-recipient
        # bubbles render the caption alongside the attachment.
        if text:
            db.add(MessageText(message_id=msg.id, body=text))
        if button_json:
            # CTA buttons ride alongside the message via the InteractiveMessage
            # row. `body_text` is the broadcast text (rendered above the CTA
            # row by the conversation view); buttons list mirrors the schema
            # used by the existing interactive renderer.
            db.add(
                InteractiveMessage(
                    message_id=msg.id,
                    kind="buttons",
                    body_text=text or "",
                    buttons=[button_json],
                )
            )
        chat.last_message_id = msg.id
        chat.last_message_preview = preview
        chat.last_activity_at = now
        if chat.is_archived:
            chat.is_archived = False
    bc = Broadcast(
        id=new_bc_id,
        owner_user_id=owner_id,
        broadcast_list_id=bl.id,
        audience_name=bl.name,
        message_text=text,
        button_json=button_json,
        attachment_url=attachment_url if has_attachment else None,
        attachment_kind=attachment_kind,
        attachment_name=payload.attachment_name if has_attachment and attachment_kind == "document" else None,
        reply_to_broadcast_id=reply_src.id if reply_src else None,
        recipient_count=len(chats),
        estimated_cost=_estimated_cost_paise(len(chats)),
        sent_at=now,
    )
    db.add(bc)
    db.commit()
    db.refresh(bc)
    return _to_broadcast_schema(db, bc)


@router.get(
    "/broadcasts/{broadcast_id}",
    response_model=BroadcastDetailSchema,
    summary="Get a sent broadcast",
    response_description="The broadcast campaign with its current recipient chat ids.",
    responses={404: {"description": "No such broadcast for this business."}},
)
def get_broadcast(broadcast_id: str, db: Session = DbSession) -> BroadcastDetailSchema:
    """Look up a single sent broadcast. Recipient chat ids are derived from the
    source audience's current members (empty list when the audience was deleted)."""
    owner_id = get_current_user_id()
    bc = (
        db.query(Broadcast)
        .filter(Broadcast.id == broadcast_id, Broadcast.owner_user_id == owner_id)
        .first()
    )
    if bc is None:
        raise HTTPException(status_code=404, detail="Broadcast not found")
    return _to_broadcast_detail_schema(db, bc)


@router.post(
    "/broadcasts/{broadcast_id}/star",
    response_model=BroadcastSchema,
    summary="Star a sent broadcast",
    response_description="The broadcast with starred_at set to the current time.",
    responses={404: {"description": "No such broadcast for this business."}},
)
def star_broadcast(broadcast_id: str, db: Session = DbSession) -> BroadcastSchema:
    """Mark a broadcast as starred — drives the star glyph next to the bubble's
    timestamp and the row's inclusion in the global Starred-messages sidebar."""
    owner_id = get_current_user_id()
    bc = (
        db.query(Broadcast)
        .filter(Broadcast.id == broadcast_id, Broadcast.owner_user_id == owner_id)
        .first()
    )
    if bc is None:
        raise HTTPException(status_code=404, detail="Broadcast not found")
    bc.starred_at = datetime.utcnow()
    db.commit()
    db.refresh(bc)
    return _to_broadcast_schema(db, bc)


@router.delete(
    "/broadcasts/{broadcast_id}/star",
    response_model=BroadcastSchema,
    summary="Unstar a sent broadcast",
    response_description="The broadcast with starred_at cleared.",
    responses={404: {"description": "No such broadcast for this business."}},
)
def unstar_broadcast(broadcast_id: str, db: Session = DbSession) -> BroadcastSchema:
    """Clear the star on a broadcast (reverses :func:`star_broadcast`)."""
    owner_id = get_current_user_id()
    bc = (
        db.query(Broadcast)
        .filter(Broadcast.id == broadcast_id, Broadcast.owner_user_id == owner_id)
        .first()
    )
    if bc is None:
        raise HTTPException(status_code=404, detail="Broadcast not found")
    bc.starred_at = None
    db.commit()
    db.refresh(bc)
    return _to_broadcast_schema(db, bc)


def _to_broadcast_detail_schema(db: Session, bc: Broadcast) -> BroadcastDetailSchema:
    recipient_ids = _member_chat_ids(db, bc.broadcast_list_id) if bc.broadcast_list_id else []
    doc_meta = _doc_meta_from_url(bc.attachment_url, bc.attachment_kind)
    return BroadcastDetailSchema(
        id=bc.id,
        audience_name=bc.audience_name,
        name=bc.name,
        message_text=bc.message_text,
        button=BroadcastButtonSchema(**bc.button_json) if bc.button_json else None,
        attachment_url=bc.attachment_url,
        attachment_kind=bc.attachment_kind,
        attachment_name=bc.attachment_name,
        attachment_preview_url=doc_meta["attachment_preview_url"],  # type: ignore[arg-type]
        attachment_page_count=doc_meta["attachment_page_count"],  # type: ignore[arg-type]
        attachment_size=doc_meta["attachment_size"],  # type: ignore[arg-type]
        attachment_ext=doc_meta["attachment_ext"],  # type: ignore[arg-type]
        starred_at=bc.starred_at,
        reply_to_broadcast_id=bc.reply_to_broadcast_id,
        reply_to_text=_reply_to_text_for(db, bc),
        recipient_count=bc.recipient_count,
        estimated_cost=bc.estimated_cost,
        sent_at=bc.sent_at,
        broadcast_list_id=bc.broadcast_list_id,
        recipient_chat_ids=recipient_ids,
        metrics_synced=bc.metrics_synced,
        metrics_synced_at=bc.metrics_synced_at,
        # Delivered count == recipients in this clone; per-recipient delivery
        # tracking would land here once a real receipts pipeline exists.
        delivered_count=bc.recipient_count,
        # Read / reply analytics aren't tracked — surface as null so the UI
        # falls back to the "—" placeholder for the right column.
        read_rate=None,
        reply_rate=None,
    )


@router.post(
    "/broadcasts/{broadcast_id}/refresh",
    response_model=BroadcastDetailSchema,
    summary="Refresh broadcast performance",
    response_description="The broadcast detail with metrics_synced=True and a fresh metrics_synced_at.",
    responses={404: {"description": "No such broadcast for this business."}},
)
def refresh_broadcast_metrics(
    broadcast_id: str, db: Session = DbSession
) -> BroadcastDetailSchema:
    """Mark a broadcast's Performance section as synced. Once flipped, the
    Delivered / Read rate / Reply rate rows stay expanded across reloads.
    Future Refresh presses bump ``metrics_synced_at`` so the "Last synced"
    subline ticks forward."""
    owner_id = get_current_user_id()
    bc = (
        db.query(Broadcast)
        .filter(Broadcast.id == broadcast_id, Broadcast.owner_user_id == owner_id)
        .first()
    )
    if bc is None:
        raise HTTPException(status_code=404, detail="Broadcast not found")
    bc.metrics_synced = True
    bc.metrics_synced_at = datetime.utcnow()
    db.commit()
    db.refresh(bc)
    return _to_broadcast_detail_schema(db, bc)


class BroadcastUpdate(BaseModel):
    """Patch payload for a broadcast — only the user-set display ``name`` is
    editable post-send. Pass ``name=null`` to clear the override and revert
    to the default "Created on …" hero label."""

    model_config = {"extra": "forbid"}
    name: Optional[str] = None


@router.patch(
    "/broadcasts/{broadcast_id}",
    response_model=BroadcastDetailSchema,
    summary="Rename a sent broadcast",
    response_description="The updated broadcast detail.",
    responses={404: {"description": "No such broadcast for this business."}},
)
def update_broadcast(
    broadcast_id: str, payload: BroadcastUpdate, db: Session = DbSession
) -> BroadcastDetailSchema:
    """Persist a user-set display ``name`` for the broadcast (drives the
    rename-broadcast inline edit on the details panel)."""
    owner_id = get_current_user_id()
    bc = (
        db.query(Broadcast)
        .filter(Broadcast.id == broadcast_id, Broadcast.owner_user_id == owner_id)
        .first()
    )
    if bc is None:
        raise HTTPException(status_code=404, detail="Broadcast not found")
    next_name = (payload.name or "").strip() or None
    bc.name = next_name
    db.commit()
    db.refresh(bc)
    return _to_broadcast_detail_schema(db, bc)


@router.delete(
    "/broadcasts/{broadcast_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a sent broadcast",
    response_description="Broadcast deleted; no content returned.",
    responses={404: {"description": "No such broadcast for this business."}},
)
def delete_broadcast(broadcast_id: str, db: Session = DbSession) -> Response:
    """Remove a sent broadcast row. The per-recipient messages already delivered
    to each chat are left alone — only the campaign-history entry is removed."""
    owner_id = get_current_user_id()
    bc = (
        db.query(Broadcast)
        .filter(Broadcast.id == broadcast_id, Broadcast.owner_user_id == owner_id)
        .first()
    )
    if bc is None:
        raise HTTPException(status_code=404, detail="Broadcast not found")
    db.delete(bc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
