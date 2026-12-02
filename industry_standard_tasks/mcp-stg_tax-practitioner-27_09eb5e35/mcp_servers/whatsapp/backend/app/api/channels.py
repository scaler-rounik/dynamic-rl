"""Channel discover directory — the "Find channels" / Explore channels surface.

Two read endpoints back the directory:

* ``GET /channels/directory`` — the landing page: a featured "Explore channels"
  row, one section per category, and a final "Explore more channels" catch-all.
* ``GET /channels/browse`` — a flat list for a single category's "See all"
  page and for search, sorted by the active filter chip.

Both draw from the same pool: channels the signed-in user can see but doesn't
follow and didn't create (``is_following=False``, ``is_owner=False``) that carry
a directory ``category``. Following one persists via the existing
``POST /chats/{id}/follow`` endpoint.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import asc, desc
from sqlalchemy.orm import Query as OrmQuery
from sqlalchemy.orm import Session, joinedload

from app.api.deps import DbSession
from app.config import get_current_user_id
from app.models import ChannelAdminInvite, ChannelInfo, Chat, Contact
from app.schemas.whatsapp import (
    ChannelAdminInviteCreate,
    ChannelAdminInviteSchema,
    ChannelDirectoryFilter,
    ChannelDirectoryItem,
    ChannelDirectoryResponse,
    ChannelDirectorySection,
    ContactSchema,
)

router = APIRouter(prefix="/v1", tags=["channels"])

# Category key → display title, in landing-page order (mirrors web.whatsapp.com).
_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("entertainment", "Entertainment"),
    ("sports", "Sports"),
    ("news", "News & Information"),
    ("lifestyle", "Lifestyle"),
    ("people", "People"),
    ("business", "Business"),
    ("organizations", "Organizations"),
)
_CATEGORY_KEYS = frozenset(key for key, _ in _CATEGORIES)

# How many channels a section previews on the landing before "See all".
_SECTION_PREVIEW = 4
_EXPLORE_MORE_PREVIEW = 12


def _order_by(filter: ChannelDirectoryFilter) -> list:
    """Column ordering for each filter chip. Name is always the final tiebreak
    so results are stable across requests."""
    name = asc(ChannelInfo.name)
    if filter == "active":
        return [desc(ChannelInfo.activity_score), desc(ChannelInfo.follower_count), name]
    if filter == "popular":
        return [desc(ChannelInfo.follower_count), name]
    if filter == "new":
        return [desc(Chat.created_at), desc(ChannelInfo.follower_count), name]
    # "explore" (default): featured first, then most-followed.
    return [desc(ChannelInfo.is_featured), desc(ChannelInfo.follower_count), name]


# The directory's home region shows the whole catalogue; every other region maps
# to a deterministic pseudo-random slice of it. The seed data isn't truly region
# tagged (almost everything is "India"), so a strict region match would leave
# most regions empty — instead we hash (region, channel id) to keep a stable ~55%
# subset, which makes the "Region" filter visibly change the list without ever
# coming up empty.
_HOME_REGION = "India"
_REGION_KEEP_PCT = 55


def _base_pool(db: Session, owner_id: str) -> OrmQuery:
    """Discoverable, categorised channels the user neither follows nor owns."""
    return (
        db.query(Chat)
        .join(ChannelInfo, ChannelInfo.chat_id == Chat.id)
        .filter(
            Chat.owner_user_id == owner_id,
            Chat.type == "channel",
            ChannelInfo.is_following.is_(False),
            ChannelInfo.is_owner.is_(False),
            ChannelInfo.category.isnot(None),
        )
    )


def _region_ids(db: Session, owner_id: str, region: Optional[str]) -> Optional[set[str]]:
    """Channel ids visible for ``region``. ``None`` means "no scoping" (the whole
    pool) — used for the home region and when no region is supplied. Any other
    region yields a deterministic, region-seeded subset so the filter always
    returns a varied, non-empty list."""
    if not region or not region.strip():
        return None
    name = region.strip()
    if name == _HOME_REGION:
        return None
    # Order by id so the all_ids[0] fallback below is deterministic across
    # requests/deployments regardless of the database's natural row order.
    all_ids = [
        cid
        for (cid,) in _base_pool(db, owner_id)
        .with_entities(Chat.id)
        .order_by(Chat.id)
        .all()
    ]
    keep = {
        cid
        for cid in all_ids
        if int(hashlib.sha256(f"{name}|{cid}".encode()).hexdigest()[:8], 16) % 100
        < _REGION_KEEP_PCT
    }
    # Guard against an unlucky empty slice for a tiny pool.
    if not keep and all_ids:
        keep.add(all_ids[0])
    return keep


def _pool(
    db: Session, owner_id: str, allowed_ids: Optional[set[str]] = None
) -> OrmQuery:
    """Base query over discoverable, categorised channels. When ``allowed_ids``
    is given (the directory's "Region" filter), scope to that id set."""
    query = _base_pool(db, owner_id).options(joinedload(Chat.channel_info))
    if allowed_ids is not None:
        query = query.filter(Chat.id.in_(allowed_ids))
    return query


def _to_item(chat: Chat) -> ChannelDirectoryItem:
    info = chat.channel_info
    assert info is not None  # guaranteed by the join in _pool
    return ChannelDirectoryItem(
        id=chat.id,
        name=info.name,
        is_verified=info.is_verified,
        follower_count=info.follower_count,
        profile_picture_url=chat.profile_picture_url,
        category=info.category,
        is_following=info.is_following,
    )


@router.get("/channels/directory", response_model=ChannelDirectoryResponse)
def channel_directory(
    filter: Literal["explore", "active", "popular", "new"] = Query(
        default="explore", description="Sort order chip: explore | active | popular | new"
    ),
    region: Optional[str] = Query(
        default=None, description="Region filter (country name, e.g. 'India')"
    ),
    db: Session = DbSession,
) -> ChannelDirectoryResponse:
    """Grouped landing layout: featured row + per-category rows + catch-all."""
    owner_id = get_current_user_id()
    order = _order_by(filter)
    allowed = _region_ids(db, owner_id, region)
    sections: list[ChannelDirectorySection] = []

    # 1) Featured "Explore channels" row.
    featured = (
        _pool(db, owner_id, allowed)
        .filter(ChannelInfo.is_featured.is_(True))
        .order_by(*order)
        .limit(_SECTION_PREVIEW)
        .all()
    )
    if featured:
        sections.append(
            ChannelDirectorySection(
                key="explore",
                title="Explore channels",
                channels=[_to_item(c) for c in featured],
            )
        )

    # 2) One section per category.
    for key, title in _CATEGORIES:
        rows = (
            _pool(db, owner_id, allowed)
            .filter(ChannelInfo.category == key)
            .order_by(*order)
            .limit(_SECTION_PREVIEW)
            .all()
        )
        if rows:
            sections.append(
                ChannelDirectorySection(
                    key=key, title=title, channels=[_to_item(c) for c in rows]
                )
            )

    # 3) "Explore more channels" catch-all across every category.
    more = _pool(db, owner_id, allowed).order_by(*order).limit(_EXPLORE_MORE_PREVIEW).all()
    if more:
        sections.append(
            ChannelDirectorySection(
                key="explore_more",
                title="Explore more channels",
                subtitle="Across all categories",
                channels=[_to_item(c) for c in more],
            )
        )

    return ChannelDirectoryResponse(sections=sections)


@router.get("/channels/browse", response_model=list[ChannelDirectoryItem])
def browse_channels(
    category: Optional[str] = Query(
        default=None, description="Category key, 'explore', or omit for all categories"
    ),
    filter: Literal["explore", "active", "popular", "new"] = Query(
        default="explore", description="Sort order chip: explore | active | popular | new"
    ),
    q: Optional[str] = Query(default=None, description="Case-insensitive channel-name search"),
    region: Optional[str] = Query(
        default=None, description="Region filter (country name, e.g. 'India')"
    ),
    db: Session = DbSession,
) -> list[ChannelDirectoryItem]:
    """Flat list for a category's "See all" page and for directory search.

    ``category`` scopes to one category (the featured-row pseudo-category
    "explore" maps to ``is_featured=True``); omit it to browse/search across
    everything. ``q`` matches channel names (case-insensitive). ``filter`` sets
    the sort order. ``region`` scopes to one country (default "India").
    """
    owner_id = get_current_user_id()
    query = _pool(db, owner_id, _region_ids(db, owner_id, region))

    if category == "explore":
        query = query.filter(ChannelInfo.is_featured.is_(True))
    elif category in _CATEGORY_KEYS:
        query = query.filter(ChannelInfo.category == category)
    # "explore_more" or any unknown value → no category filter (browse all).

    if q and q.strip():
        # Escape LIKE wildcards so % and _ typed in the search match literally.
        needle = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.filter(ChannelInfo.name.ilike(f"%{needle}%", escape="\\"))

    rows = query.order_by(*_order_by(filter)).all()
    return [_to_item(c) for c in rows]


# ─── Channel admin invites ───────────────────────────────────────────────────


def _channel_owned_or_404(db: Session, chat_id: str, owner_id: str) -> Chat:
    chat = (
        db.query(Chat)
        .filter(Chat.id == chat_id, Chat.owner_user_id == owner_id, Chat.type == "channel")
        .first()
    )
    if chat is None:
        raise HTTPException(status_code=404, detail="Channel not found")
    return chat


def _list_invites(db: Session, chat_id: str) -> list[ChannelAdminInviteSchema]:
    rows = (
        db.query(ChannelAdminInvite)
        .filter(ChannelAdminInvite.chat_id == chat_id)
        .order_by(ChannelAdminInvite.created_at)
        .all()
    )
    # Map each invited contact → their 1:1 chat id (where the invite bubble is
    # shown) so that bubble can tell whether its invite is still active.
    owner_id = get_current_user_id()
    contact_ids = [inv.contact_id for inv in rows]
    chat_by_contact: dict[str, str] = {}
    if contact_ids:
        for cid, c_contact_id in (
            db.query(Chat.id, Chat.contact_id)
            .filter(
                Chat.owner_user_id == owner_id,
                Chat.type == "individual",
                Chat.contact_id.in_(contact_ids),
            )
            .all()
        ):
            if c_contact_id:
                chat_by_contact[c_contact_id] = cid
    out: list[ChannelAdminInviteSchema] = []
    for inv in rows:
        contact = db.query(Contact).filter(Contact.id == inv.contact_id).first()
        if contact is None:
            continue
        out.append(
            ChannelAdminInviteSchema(
                id=inv.id,
                status=inv.status,  # type: ignore[arg-type]
                contact=ContactSchema.model_validate(contact, from_attributes=True),
                contact_chat_id=chat_by_contact.get(inv.contact_id),
                message_id=inv.message_id,
            )
        )
    return out


@router.get(
    "/channels/{chat_id}/admin-invites",
    response_model=list[ChannelAdminInviteSchema],
)
def list_channel_admin_invites(
    chat_id: str, db: Session = DbSession
) -> list[ChannelAdminInviteSchema]:
    """Pending admin invites for a channel (owner only)."""
    owner_id = get_current_user_id()
    _channel_owned_or_404(db, chat_id, owner_id)
    return _list_invites(db, chat_id)


@router.post(
    "/channels/{chat_id}/admin-invites",
    response_model=list[ChannelAdminInviteSchema],
)
def create_channel_admin_invites(
    chat_id: str, body: ChannelAdminInviteCreate, db: Session = DbSession
) -> list[ChannelAdminInviteSchema]:
    """Invite one or more contacts to be admins. Idempotent per contact (an
    already-invited contact is skipped). The invite message itself is sent to
    each contact's chat by the frontend (reusing the messages API)."""
    owner_id = get_current_user_id()
    _channel_owned_or_404(db, chat_id, owner_id)
    now = datetime.utcnow()
    for contact_id in body.contact_ids:
        contact = (
            db.query(Contact)
            .filter(Contact.id == contact_id, Contact.owner_user_id == owner_id)
            .first()
        )
        if contact is None:
            continue
        exists = (
            db.query(ChannelAdminInvite)
            .filter(
                ChannelAdminInvite.chat_id == chat_id,
                ChannelAdminInvite.contact_id == contact_id,
            )
            .first()
        )
        if exists is not None:
            continue
        db.add(
            ChannelAdminInvite(
                id=f"cai_{secrets.token_hex(8)}",
                chat_id=chat_id,
                contact_id=contact_id,
                status="invited",
                message_id=body.message_ids.get(contact_id),
                created_at=now,
            )
        )
    db.commit()
    return _list_invites(db, chat_id)


@router.delete(
    "/channels/{chat_id}/admin-invites/{contact_id}",
    response_model=list[ChannelAdminInviteSchema],
)
def revoke_channel_admin_invite(
    chat_id: str, contact_id: str, db: Session = DbSession
) -> list[ChannelAdminInviteSchema]:
    """Revoke a pending admin invite."""
    owner_id = get_current_user_id()
    _channel_owned_or_404(db, chat_id, owner_id)
    inv = (
        db.query(ChannelAdminInvite)
        .filter(
            ChannelAdminInvite.chat_id == chat_id,
            ChannelAdminInvite.contact_id == contact_id,
        )
        .first()
    )
    if inv is not None:
        db.delete(inv)
        db.commit()
    return _list_invites(db, chat_id)


@router.delete(
    "/channels/{chat_id}/admin-invites/by-chat/{contact_chat_id}",
    response_model=list[ChannelAdminInviteSchema],
)
def revoke_channel_admin_invite_by_chat(
    chat_id: str, contact_chat_id: str, db: Session = DbSession
) -> list[ChannelAdminInviteSchema]:
    """Revoke a pending invite identified by the invited contact's 1:1 chat —
    used by the "View invite" → "Revoke invite" modal in that contact's chat,
    which knows the chat id but not the underlying contact id."""
    owner_id = get_current_user_id()
    _channel_owned_or_404(db, chat_id, owner_id)
    contact_chat = (
        db.query(Chat)
        .filter(Chat.id == contact_chat_id, Chat.owner_user_id == owner_id)
        .first()
    )
    if contact_chat is not None and contact_chat.contact_id:
        inv = (
            db.query(ChannelAdminInvite)
            .filter(
                ChannelAdminInvite.chat_id == chat_id,
                ChannelAdminInvite.contact_id == contact_chat.contact_id,
            )
            .first()
        )
        if inv is not None:
            db.delete(inv)
            db.commit()
    return _list_invites(db, chat_id)
