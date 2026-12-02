"""Communities list endpoint — powers the left-rail Communities panel.

Returns every community owned by the signed-in user with its groups pre-split
into the three buckets the UI renders: the pinned announcement group, the
groups the owner is in, and the groups they can still join.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.deps import DbSession
from app.config import get_current_user_id
from app.models import (
    Chat,
    Community,
    CommunityAdmin,
    CommunityGroup,
    CommunityMember,
    Contact,
    GroupInfo,
    GroupMember,
    Message,
    MessageText,
    User,
)
from app.schemas.whatsapp import (
    CommunityAdminSchema,
    CommunityDetailSchema,
    CommunityGroupSchema,
    CommunityMemberSchema,
    CommunitySchema,
)

_JOINED_NOTICE = "You joined from the community"

router = APIRouter(prefix="/v1", tags=["communities"])


def _initials(name: str) -> str:
    parts = [p for p in name.split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:1].upper()
    return (parts[0][:1] + parts[-1][:1]).upper()


def _group_to_schema(
    g: CommunityGroup,
    created_by_name: str | None = None,
    created_at: datetime | None = None,
    is_muted: bool = False,
    muted_until: datetime | None = None,
    member_count_override: int | None = None,
    member_avatars: list[str] | None = None,
) -> CommunityGroupSchema:
    return CommunityGroupSchema(
        id=g.id,
        name=g.name,
        profile_picture_url=g.profile_picture_url,
        avatar_initials=_initials(g.name),
        description=g.description,
        is_announcement=g.is_announcement,
        is_member=g.is_member,
        is_suggested=g.is_suggested,
        is_cancelled=g.is_cancelled,
        is_muted=is_muted,
        muted_until=muted_until if is_muted else None,
        member_count=member_count_override if member_count_override is not None else g.member_count,
        last_message_preview=g.last_message_preview,
        last_message_sender_prefix=g.last_message_sender_prefix,
        last_activity_at=g.last_activity_at,
        unread_count=g.unread_count,
        chat_id=g.chat_id,
        created_by_name=created_by_name,
        created_at=created_at,
        member_avatars=member_avatars or [],
    )


@router.get("/communities", response_model=list[CommunitySchema])
def list_communities(db: Session = DbSession) -> list[CommunitySchema]:
    communities = (
        db.query(Community)
        .options(selectinload(Community.groups))
        .filter(
            Community.owner_user_id == get_current_user_id(),
            # Exited communities (⋮ → Exit community) stay in the DB for their
            # announcement-chat preview but drop out of the Communities list.
            Community.is_member.is_(True),
        )
        .order_by(Community.sort_order.asc(), Community.name.asc())
        .all()
    )

    # Batch-load each member group's chat creation time (group-info footer)
    # and mute state (the sidebar muted-bell glyph) in one pass — no N+1.
    chat_ids = [g.chat_id for c in communities for g in c.groups if g.chat_id]
    created_at_by_chat: dict[str, datetime] = {}
    muted_until_by_chat: dict[str, datetime | None] = {}
    if chat_ids:
        for cid, created, muted_until in (
            db.query(Chat.id, Chat.created_at, Chat.muted_until)
            .filter(Chat.id.in_(chat_ids))
            .all()
        ):
            created_at_by_chat[cid] = created
            muted_until_by_chat[cid] = muted_until
    # Batch-count actual participants per group chat so the displayed member
    # count reflects real membership (group_members) — not the seeded
    # CommunityGroup.member_count. Chats with members appear here; groups with
    # no backing chat (joinable suggestions) keep their stored figure.
    members_by_chat: dict[str, int] = {}
    if chat_ids:
        for cid, cnt in (
            db.query(GroupMember.chat_id, func.count(GroupMember.user_jid))
            .filter(GroupMember.chat_id.in_(chat_ids))
            .group_by(GroupMember.chat_id)
            .all()
        ):
            members_by_chat[cid] = cnt
    now = datetime.utcnow()

    # Seeded avatar pool for the "Join group" modal's member-preview cluster.
    # Joinable groups have no real roster (just a count), so we show a few real
    # seeded contact photos as a preview — deterministic per group so the
    # cluster stays stable across reloads.
    avatar_pool = [
        url
        for (url,) in db.query(Contact.profile_picture_url)
        .filter(
            Contact.owner_user_id == get_current_user_id(),
            Contact.profile_picture_url.isnot(None),
        )
        .order_by(Contact.jid)
        .all()
        if url
    ]

    def _avatar_preview(group_id: str, count: int = 5) -> list[str]:
        if not avatar_pool:
            return []
        offset = int(hashlib.md5(group_id.encode()).hexdigest(), 16) % len(avatar_pool)
        n = min(count, len(avatar_pool))
        return [avatar_pool[(offset + i) % len(avatar_pool)] for i in range(n)]

    result: list[CommunitySchema] = []
    for c in communities:
        announcement: CommunityGroupSchema | None = None
        member_groups: list[CommunityGroupSchema] = []
        joinable_groups: list[CommunityGroupSchema] = []
        suggested_groups: list[CommunityGroupSchema] = []

        # `c.groups` is ordered by sort_order via the relationship.
        for g in c.groups:
            muted_until = muted_until_by_chat.get(g.chat_id) if g.chat_id else None
            # Joinable groups (not announcement / suggested / already-in) get a
            # member-avatar preview for the "Join group" modal.
            is_joinable = not g.is_announcement and not g.is_suggested and not g.is_member
            schema = _group_to_schema(
                g,
                created_by_name=c.created_by_name,
                # Backing chat's creation time; joinable groups have no chat, so
                # fall back to the community's date for the "Join group" modal.
                created_at=(created_at_by_chat.get(g.chat_id) if g.chat_id else None)
                or c.created_at,
                is_muted=bool(muted_until and muted_until > now),
                muted_until=muted_until,
                member_count_override=members_by_chat.get(g.chat_id) if g.chat_id else None,
                member_avatars=_avatar_preview(g.id) if is_joinable else None,
            )
            if g.is_announcement:
                announcement = schema
            elif g.is_suggested:
                suggested_groups.append(schema)
            elif g.is_member:
                member_groups.append(schema)
            else:
                joinable_groups.append(schema)

        result.append(
            CommunitySchema(
                id=c.id,
                name=c.name,
                profile_picture_url=c.profile_picture_url,
                avatar_initials=_initials(c.name),
                description=c.description,
                announcement=announcement,
                member_groups=member_groups,
                joinable_groups=joinable_groups,
                suggested_groups=suggested_groups,
            )
        )

    return result


@router.get("/communities/{community_id}", response_model=CommunityDetailSchema)
def get_community(community_id: str, db: Session = DbSession) -> CommunityDetailSchema:
    community = (
        db.query(Community)
        .options(selectinload(Community.groups), selectinload(Community.members))
        .filter(
            Community.id == community_id,
            Community.owner_user_id == get_current_user_id(),
        )
        .first()
    )
    if community is None:
        raise HTTPException(status_code=404, detail="community not found")

    announcement_chat_id: str | None = None
    for g in community.groups:
        if g.is_announcement:
            announcement_chat_id = g.chat_id
            break

    members = [
        CommunityMemberSchema(
            id=m.id,
            name="You" if m.is_self else m.name,
            about=m.about,
            profile_picture_url=m.profile_picture_url,
            avatar_initials=_initials(m.name) if m.name else None,
            role=m.role,
            is_self=m.is_self,
        )
        for m in community.members
    ]

    return CommunityDetailSchema(
        id=community.id,
        name=community.name,
        profile_picture_url=community.profile_picture_url,
        avatar_initials=_initials(community.name),
        description=community.description,
        group_count=len(community.groups),
        created_by_name=community.created_by_name,
        created_at=community.created_at,
        announcement_chat_id=announcement_chat_id,
        members=members,
    )


@router.get(
    "/communities/{community_id}/admins",
    response_model=list[CommunityAdminSchema],
)
def list_community_admins(
    community_id: str, db: Session = DbSession
) -> list[CommunityAdminSchema]:
    community = (
        db.query(Community)
        .filter(
            Community.id == community_id,
            Community.owner_user_id == get_current_user_id(),
        )
        .first()
    )
    if community is None:
        raise HTTPException(status_code=404, detail="community not found")

    admins = (
        db.query(CommunityAdmin)
        .filter(CommunityAdmin.community_id == community_id)
        .order_by(CommunityAdmin.sort_order.asc())
        .all()
    )

    # Match each admin to a saved contact by phone (one batched query, no N+1).
    # A saved admin shows the contact's name + avatar; an unsaved admin shows
    # their phone number instead (name=None → the sheet renders the number),
    # mirroring WhatsApp. The JID lets the sheet open the 1:1 chat either way.
    phones = [a.phone_e164 for a in admins if a.phone_e164]
    contact_by_phone: dict[str, Contact] = {}
    if phones:
        for ct in (
            db.query(Contact)
            .filter(
                Contact.owner_user_id == get_current_user_id(),
                Contact.phone_e164.in_(phones),
            )
            .all()
        ):
            if ct.phone_e164:
                contact_by_phone[ct.phone_e164] = ct

    def _jid_from_phone(phone: str | None) -> str | None:
        if not phone:
            return None
        digits = "".join(ch for ch in phone if ch.isdigit())
        return f"{digits}@s.whatsapp.net" if digits else None

    result: list[CommunityAdminSchema] = []
    for a in admins:
        con = contact_by_phone.get(a.phone_e164) if a.phone_e164 else None
        if con is not None:
            # Saved contact → show the saved name + their avatar.
            name = con.saved_name or con.push_name or a.phone_e164
            result.append(
                CommunityAdminSchema(
                    id=a.id,
                    name=name,
                    phone_e164=a.phone_e164,
                    about=con.about or a.about,
                    profile_picture_url=con.profile_picture_url or a.profile_picture_url,
                    avatar_initials=_initials(name) if name else None,
                    jid=con.jid,
                )
            )
        else:
            # Not a saved contact. With a phone, show the number (name=None so
            # the sheet renders the phone). Without a phone, fall back to the
            # seeded name (the row can't show a number it doesn't have).
            name = None if a.phone_e164 else a.name
            result.append(
                CommunityAdminSchema(
                    id=a.id,
                    name=name,
                    phone_e164=a.phone_e164,
                    about=a.about,
                    profile_picture_url=a.profile_picture_url,
                    avatar_initials=_initials(name) if name else None,
                    jid=_jid_from_phone(a.phone_e164),
                )
            )
    return result


class MemberChatSchema(BaseModel):
    """Response for opening a 1:1 chat with a community member."""

    chat_id: str


@router.post(
    "/communities/{community_id}/members/{member_id}/chat",
    response_model=MemberChatSchema,
)
def open_member_chat(
    community_id: str, member_id: str, db: Session = DbSession
) -> MemberChatSchema:
    """Open (or create) the signed-in user's 1:1 chat with a community member,
    powering the Community-info member menu's "Message {name}" / "View {name}"
    actions. Idempotent: keyed by a stable per-member jid so re-opening returns
    the same chat. The member may not be a saved Contact, so the chat carries
    `title=member.name` (the list serialiser falls back to `chat.title` when
    there's no linked contact) and `contact_id` stays NULL."""
    owner_id = get_current_user_id()
    community = (
        db.query(Community)
        .filter(Community.id == community_id, Community.owner_user_id == owner_id)
        .first()
    )
    if community is None:
        raise HTTPException(status_code=404, detail="community not found")

    member = (
        db.query(CommunityMember)
        .filter(
            CommunityMember.id == member_id,
            CommunityMember.community_id == community_id,
        )
        .first()
    )
    if member is None:
        raise HTTPException(status_code=404, detail="member not found")
    if member.is_self:
        raise HTTPException(status_code=400, detail="cannot open a chat with yourself here")

    # Prefer the member's real Contact (and its real jid) when one exists for
    # this owner, so "Message {name}" lands in the existing 1:1 thread instead
    # of spawning a duplicate synthetic chat. CommunityMember has no
    # contact_id / phone, so match by name (case-insensitive) against
    # Contact.saved_name or Contact.push_name.
    contact = None
    if member.name:
        member_name_lower = member.name.lower()
        contact = (
            db.query(Contact)
            .filter(
                Contact.owner_user_id == owner_id,
                (func.lower(Contact.saved_name) == member_name_lower)
                | (func.lower(Contact.push_name) == member_name_lower),
            )
            .first()
        )

    if contact is not None and contact.jid:
        jid = contact.jid
    else:
        # Fallback: stable synthetic jid so the find-or-create is idempotent
        # per member. sha256 of member.id gives a deterministic 32-char hex
        # token; the full jid is 55 chars — well within Chat.jid's 80-char
        # column limit.
        member_token = hashlib.sha256(member.id.encode("utf-8")).hexdigest()[:32]
        jid = f"cmember-{member_token}@s.whatsapp.net"

    existing = (
        db.query(Chat)
        .filter(
            Chat.owner_user_id == owner_id,
            Chat.jid == jid,
            Chat.type == "individual",
        )
        .first()
    )
    if existing is not None:
        return MemberChatSchema(chat_id=existing.id)
    now = datetime.utcnow()
    chat = Chat(
        id=f"chat_{secrets.token_hex(8)}",
        owner_user_id=owner_id,
        jid=jid,
        type="individual",
        contact_id=contact.id if contact else None,
        title=member.name,
        last_activity_at=now,
    )
    db.add(chat)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # A concurrent request beat us to the insert; return the row it created.
        existing = (
            db.query(Chat)
            .filter(
                Chat.owner_user_id == owner_id,
                Chat.jid == jid,
                Chat.type == "individual",
            )
            .first()
        )
        if existing is not None:
            return MemberChatSchema(chat_id=existing.id)
        raise
    db.refresh(chat)
    return MemberChatSchema(chat_id=chat.id)


@router.post(
    "/communities/{community_id}/groups/{group_id}/join",
    response_model=CommunityGroupSchema,
)
def join_community_group(
    community_id: str, group_id: str, db: Session = DbSession
) -> CommunityGroupSchema:
    """Join a community group ("Groups you can join" → "Groups you're in").

    Flips ``is_member`` and — when the joinable group has no backing chat yet —
    creates one (group_info + the owner as a member + a "You joined from the
    community" system message) so the group opens as a real conversation.
    """
    owner_id = get_current_user_id()
    community = (
        db.query(Community)
        .filter(Community.id == community_id, Community.owner_user_id == owner_id)
        .first()
    )
    if community is None:
        raise HTTPException(status_code=404, detail="community not found")

    group = (
        db.query(CommunityGroup)
        .filter(CommunityGroup.id == group_id, CommunityGroup.community_id == community_id)
        .first()
    )
    if group is None:
        raise HTTPException(status_code=404, detail="group not found")
    if group.is_announcement:
        raise HTTPException(status_code=400, detail="cannot join the announcement group")

    # Idempotent — already a member just echoes the current state back.
    if group.is_member:
        return _group_to_schema(group)

    now = datetime.utcnow()
    me = db.query(User).filter(User.id == owner_id).first()
    my_jid = me.jid if me else None

    # Resolve the backing chat. It can be absent because the group never had
    # one (first join) OR because it was deleted after a prior exit ("Exit and
    # delete for me", or "Delete group" from group info) which leaves a
    # dangling chat_id — both cases need a fresh chat materialised.
    existing_chat = (
        db.query(Chat)
        .filter(Chat.id == group.chat_id, Chat.owner_user_id == owner_id)
        .first()
        if group.chat_id
        else None
    )

    if existing_chat is None:
        # Materialise a real group chat so the conversation (messages +
        # members + group info) can render and the composer is unlocked.
        chat_id = f"chat_{secrets.token_hex(8)}"
        chat = Chat(
            id=chat_id,
            owner_user_id=owner_id,
            jid=f"{secrets.token_hex(10)}@g.us",
            type="group",
            title=group.name,
            profile_picture_url=group.profile_picture_url,
            last_message_preview=_JOINED_NOTICE,
            last_activity_at=now,
            created_at=now,
        )
        db.add(chat)
        db.flush()
        group_info = GroupInfo(
            chat_id=chat_id,
            subject=group.name,
            member_count=group.member_count + 1,
        )
        db.add(group_info)
        if my_jid:
            db.add(GroupMember(id=f"gm_{secrets.token_hex(8)}", chat_id=chat_id, user_jid=my_jid, role="member", joined_at=now))
        # Materialise the group's existing members so the roster — and the
        # member count, which is derived from group_members — reflects a real
        # community group, not just the joining user. Draw from the real seeded
        # contact pool so members show recognisable names (not fabricated
        # numbers); rotate the pool per group so different groups don't list an
        # identical roster, and fall back to generated numbers only if the pool
        # is smaller than the target. `member_count` is the group's realistic
        # size from the seed; cap defensively against a large pre-reset value.
        target = min(group.member_count, 80)
        pool = [
            jid
            for (jid,) in db.query(Contact.jid)
            .filter(
                Contact.owner_user_id == owner_id,
                Contact.jid != my_jid,
                # Personal contacts only — exclude group/newsletter/channel jids
                # so the roster shows real people, not internal ids.
                Contact.jid.like("%@s.whatsapp.net"),
            )
            .order_by(Contact.jid.asc())
            .all()
        ]
        offset = (sum(ord(ch) for ch in group.id) % len(pool)) if pool else 0
        roster_jids = (pool[offset:] + pool[:offset])[:target]
        # Top up with distinct generated numbers if the contact pool runs short.
        for i in range(len(roster_jids), target):
            roster_jids.append(f"91{9700000000 + i}@s.whatsapp.net")
        for jid in roster_jids:
            db.add(
                GroupMember(
                    id=f"gm_{secrets.token_hex(8)}",
                    chat_id=chat_id,
                    user_jid=jid,
                    role="member",
                    joined_at=now,
                )
            )
        db.flush()
        group_info.member_count = (
            db.query(GroupMember).filter(GroupMember.chat_id == chat_id).count()
        )
        sys_id = f"m_{secrets.token_hex(8)}"
        db.add(
            Message(
                id=sys_id,
                chat_id=chat_id,
                sender_jid=my_jid,
                from_me=True,
                timestamp=now,
                type="system",
                status=4,
            )
        )
        db.flush()
        db.add(MessageText(message_id=sys_id, body=_JOINED_NOTICE))
        chat.last_message_id = sys_id
        group.chat_id = chat_id
    else:
        # Re-join while the backing chat still exists (plain "Exit group") —
        # the self membership row was dropped on exit. Re-add it so the
        # conversation composer unlocks (the /members feed reports is_self
        # again), refresh the member count, and drop a fresh "You joined" pill.
        if my_jid:
            self_row = (
                db.query(GroupMember)
                .filter(
                    GroupMember.chat_id == existing_chat.id,
                    GroupMember.user_jid == my_jid,
                )
                .first()
            )
            if self_row is None:
                db.add(
                    GroupMember(
                        id=f"gm_{secrets.token_hex(8)}",
                        chat_id=existing_chat.id,
                        user_jid=my_jid,
                        role="member",
                        joined_at=now,
                    )
                )
                db.flush()
            if existing_chat.group_info is not None:
                existing_chat.group_info.member_count = (
                    db.query(GroupMember)
                    .filter(GroupMember.chat_id == existing_chat.id)
                    .count()
                )
            sys_id = f"m_{secrets.token_hex(8)}"
            db.add(
                Message(
                    id=sys_id,
                    chat_id=existing_chat.id,
                    sender_jid=my_jid,
                    from_me=True,
                    timestamp=now,
                    type="system",
                    status=4,
                )
            )
            db.flush()
            db.add(MessageText(message_id=sys_id, body=_JOINED_NOTICE))
            existing_chat.last_message_id = sys_id
            existing_chat.last_message_preview = _JOINED_NOTICE
            existing_chat.last_activity_at = now

    group.is_member = True
    group.member_count += 1
    group.last_message_preview = _JOINED_NOTICE
    group.last_activity_at = now

    db.commit()
    db.refresh(group)
    member_total = (
        db.query(GroupMember).filter(GroupMember.chat_id == group.chat_id).count()
        if group.chat_id
        else None
    )
    return _group_to_schema(
        group,
        created_by_name=community.created_by_name,
        created_at=now,
        member_count_override=member_total,
    )


@router.post(
    "/communities/{community_id}/groups/{group_id}/exit",
    response_model=CommunityGroupSchema,
)
def exit_community_group(
    community_id: str,
    group_id: str,
    mode: str = "exit",
    db: Session = DbSession,
) -> CommunityGroupSchema:
    """Exit a community group ("Groups you're in" → "Groups you can join").

    Inverse of :func:`join_community_group`. ``mode="exit"`` keeps the backing
    chat (history stays viewable, but the composer locks because the user is no
    longer a member) and drops a "You left" system pill. ``mode="delete"``
    ("Exit and delete for me") additionally hard-deletes the chat + its
    messages so no history remains on this device.
    """
    if mode not in ("exit", "delete"):
        raise HTTPException(status_code=400, detail="unsupported exit mode")
    owner_id = get_current_user_id()
    community = (
        db.query(Community)
        .filter(Community.id == community_id, Community.owner_user_id == owner_id)
        .first()
    )
    if community is None:
        raise HTTPException(status_code=404, detail="community not found")

    group = (
        db.query(CommunityGroup)
        .filter(CommunityGroup.id == group_id, CommunityGroup.community_id == community_id)
        .first()
    )
    if group is None:
        raise HTTPException(status_code=404, detail="group not found")
    if group.is_announcement:
        raise HTTPException(status_code=400, detail="cannot exit the announcement group")

    # Idempotent — already left just echoes the current state back.
    if not group.is_member:
        return _group_to_schema(group, created_by_name=community.created_by_name)

    now = datetime.utcnow()
    me = db.query(User).filter(User.id == owner_id).first()
    my_jid = me.jid if me else None

    chat = (
        db.query(Chat)
        .filter(Chat.id == group.chat_id, Chat.owner_user_id == owner_id)
        .first()
        if group.chat_id
        else None
    )

    if mode == "delete" and chat is not None:
        # "Exit and delete for me" — wipe the chat + its messages locally so no
        # history remains (mirrors DELETE /chats/{chat_id}). The ORM cascade on
        # Chat → group_info → members removes the membership rows.
        db.query(Message).filter(Message.chat_id == chat.id).delete(
            synchronize_session=False
        )
        group.chat_id = None
        db.delete(chat)
    elif chat is not None and my_jid:
        # Plain "Exit group" — drop the membership row so the conversation
        # composer locks (the /members feed no longer reports is_self), leave a
        # "You left" system pill, and keep the chat + history intact.
        self_row = (
            db.query(GroupMember)
            .filter(GroupMember.chat_id == chat.id, GroupMember.user_jid == my_jid)
            .first()
        )
        if self_row is not None:
            db.delete(self_row)
            db.flush()
        if chat.group_info is not None:
            chat.group_info.member_count = (
                db.query(GroupMember).filter(GroupMember.chat_id == chat.id).count()
            )
        sys_id = f"m_{secrets.token_hex(8)}"
        db.add(
            Message(
                id=sys_id,
                chat_id=chat.id,
                sender_jid=my_jid,
                from_me=True,
                timestamp=now,
                type="system",
                status=4,
            )
        )
        db.flush()
        db.add(MessageText(message_id=sys_id, body="You left"))
        chat.last_message_id = sys_id
        chat.last_message_preview = "You left"
        chat.last_activity_at = now

    # Record the exit in the community's Announcements group so it surfaces in
    # the left tab (mirrors WhatsApp: 'The group "<name>" was removed').
    announcement = (
        db.query(CommunityGroup)
        .filter(
            CommunityGroup.community_id == community_id,
            CommunityGroup.is_announcement.is_(True),
        )
        .first()
    )
    if announcement is not None and announcement.chat_id:
        notice = f'The group "{group.name}" was removed'
        ann_sys_id = f"m_{secrets.token_hex(8)}"
        db.add(
            Message(
                id=ann_sys_id,
                chat_id=announcement.chat_id,
                sender_jid=my_jid,
                from_me=True,
                timestamp=now,
                type="system",
                status=4,
            )
        )
        db.flush()
        db.add(MessageText(message_id=ann_sys_id, body=notice))
        ann_chat = db.query(Chat).filter(Chat.id == announcement.chat_id).first()
        if ann_chat is not None:
            ann_chat.last_message_id = ann_sys_id
            ann_chat.last_message_preview = notice
            ann_chat.last_activity_at = now
        # The Communities-list preview reads the announcement group's own
        # last_message_preview, so mirror it here too.
        announcement.last_message_preview = notice
        announcement.last_activity_at = now

    group.is_member = False
    group.member_count = max(0, group.member_count - 1)

    db.commit()
    db.refresh(group)
    return _group_to_schema(group, created_by_name=community.created_by_name)


class SuggestGroupsRequest(BaseModel):
    """Existing group chats a member proposes to add to the community."""

    chat_ids: list[str]


class SuggestNewGroupRequest(BaseModel):
    """A brand-new group a member proposes (no backing chat yet)."""

    name: str
    description: str | None = Field(default=None, max_length=512)


@router.post(
    "/communities/{community_id}/groups/suggest",
    response_model=list[CommunityGroupSchema],
)
def suggest_community_groups(
    community_id: str, body: SuggestGroupsRequest, db: Session = DbSession
) -> list[CommunityGroupSchema]:
    """Propose existing group chats for a community ("Add existing group").

    Each becomes a ``is_suggested`` CommunityGroup row (pending admin approval),
    surfaced under "Groups you suggested" in the expanded community view.
    """
    owner_id = get_current_user_id()
    community = (
        db.query(Community)
        .options(selectinload(Community.groups))
        .filter(Community.id == community_id, Community.owner_user_id == owner_id)
        .first()
    )
    if community is None:
        raise HTTPException(status_code=404, detail="community not found")

    existing_chat_ids = {g.chat_id for g in community.groups if g.chat_id}
    max_sort = max((g.sort_order for g in community.groups), default=0)
    now = datetime.utcnow()

    # web.whatsapp.com: a community *admin* adding an existing group adds it
    # straight into "Groups you're in" and posts `Group "X" was added` in the
    # announcement group. Only non-admin members' picks become pending
    # suggestions that wait for admin approval.
    self_member = (
        db.query(CommunityMember)
        .filter(
            CommunityMember.community_id == community_id,
            CommunityMember.is_self.is_(True),
        )
        .first()
    )
    is_admin = bool(self_member and self_member.role == "admin")
    announcement_chat: Chat | None = None
    if is_admin:
        ann_group = next(
            (g for g in community.groups if g.is_announcement and g.chat_id), None
        )
        if ann_group is not None:
            announcement_chat = db.query(Chat).filter(Chat.id == ann_group.chat_id).first()
    me = db.query(User).filter(User.id == owner_id).first()

    created: list[CommunityGroup] = []
    for chat_id in body.chat_ids:
        if chat_id in existing_chat_ids:
            continue
        chat = (
            db.query(Chat)
            .filter(Chat.id == chat_id, Chat.owner_user_id == owner_id, Chat.type == "group")
            .first()
        )
        if chat is None:
            continue
        # Group chats carry their display name on group_info.subject; the
        # chats.title column is often null for them.
        group_name = (
            (chat.group_info.subject if chat.group_info else None)
            or chat.title
            or "Group"
        )
        max_sort += 1
        group = CommunityGroup(
            id=f"cg_{secrets.token_hex(8)}",
            community_id=community_id,
            chat_id=chat_id,
            name=group_name,
            profile_picture_url=chat.profile_picture_url,
            is_announcement=False,
            is_member=True,
            is_suggested=not is_admin,
            member_count=chat.group_info.member_count if chat.group_info else 0,
            # Suggestion timestamp — surfaced as "Suggested on …" in Pending groups.
            last_activity_at=now,
            sort_order=max_sort,
        )
        db.add(group)
        created.append(group)
        existing_chat_ids.add(chat_id)
        if is_admin and announcement_chat is not None:
            # Mirror the reference: the announcement group gets a centred
            # system pill announcing the new group.
            sys_id = f"m_{secrets.token_hex(8)}"
            sys_text = f'Group "{group_name}" was added'
            db.add(
                Message(
                    id=sys_id,
                    chat_id=announcement_chat.id,
                    sender_jid=me.jid if me else None,
                    from_me=True,
                    timestamp=now,
                    type="system",
                    status=4,
                )
            )
            db.flush()
            db.add(MessageText(message_id=sys_id, body=sys_text))
            announcement_chat.last_message_id = sys_id
            announcement_chat.last_message_preview = sys_text
            announcement_chat.last_activity_at = now
            # …and the added group itself gets "You added this group to the
            # community: <name>" as its latest system pill / sidebar preview.
            grp_sys_id = f"m_{secrets.token_hex(8)}"
            grp_sys_text = f"You added this group to the community: {community.name}"
            db.add(
                Message(
                    id=grp_sys_id,
                    chat_id=chat.id,
                    sender_jid=me.jid if me else None,
                    from_me=True,
                    timestamp=now,
                    type="system",
                    status=4,
                )
            )
            db.flush()
            db.add(MessageText(message_id=grp_sys_id, body=grp_sys_text))
            chat.last_message_id = grp_sys_id
            chat.last_message_preview = grp_sys_text
            chat.last_activity_at = now

    db.commit()
    for g in created:
        db.refresh(g)
    return [
        _group_to_schema(g, created_by_name=community.created_by_name) for g in created
    ]


@router.delete("/communities/{community_id}")
def delete_community(
    community_id: str, mode: str = "delete", db: Session = DbSession
) -> Response:
    """Exit / delete a community (⋮ → Exit community / Exit and delete for me).

    ``mode="exit"`` (Exit community): soft-leave — flip ``is_member`` to False so
    the community leaves the Communities list while its announcement chat stays
    around for a read-only preview ("You're no longer a member.").

    ``mode="delete"`` (Exit and delete for me, the default): hard-delete the
    community; its groups, admins and member rows cascade away.
    """
    # Fail fast on an unknown mode rather than silently hard-deleting.
    if mode not in ("exit", "delete"):
        raise HTTPException(status_code=400, detail="mode must be 'exit' or 'delete'")
    owner_id = get_current_user_id()
    community = (
        db.query(Community)
        .filter(Community.id == community_id, Community.owner_user_id == owner_id)
        .first()
    )
    if community is None:
        raise HTTPException(status_code=404, detail="community not found")

    if mode == "exit":
        community.is_member = False
    else:
        db.delete(community)
    db.commit()
    return Response(status_code=204)


@router.post(
    "/communities/{community_id}/groups/suggest-new",
    response_model=CommunityGroupSchema,
)
def suggest_new_community_group(
    community_id: str, body: SuggestNewGroupRequest, db: Session = DbSession
) -> CommunityGroupSchema:
    """Propose a brand-new group for a community ("Create new group").

    Creates a ``is_suggested`` CommunityGroup with no backing chat — it surfaces
    under "Suggested new groups" in Pending groups until an admin approves it.
    """
    owner_id = get_current_user_id()
    community = (
        db.query(Community)
        .options(selectinload(Community.groups))
        .filter(Community.id == community_id, Community.owner_user_id == owner_id)
        .first()
    )
    if community is None:
        raise HTTPException(status_code=404, detail="community not found")

    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="group name required")

    description = (body.description or "").strip() or None
    max_sort = max((g.sort_order for g in community.groups), default=0)
    group = CommunityGroup(
        id=f"cg_{secrets.token_hex(8)}",
        community_id=community_id,
        chat_id=None,
        name=name,
        description=description,
        is_announcement=False,
        is_member=True,
        is_suggested=True,
        member_count=0,
        last_activity_at=datetime.utcnow(),
        sort_order=max_sort + 1,
    )
    db.add(group)
    db.commit()
    db.refresh(group)
    return _group_to_schema(group, created_by_name=community.created_by_name)


@router.delete(
    "/communities/{community_id}/groups/{group_id}/suggestion",
    response_model=CommunityGroupSchema,
)
def withdraw_community_group_suggestion(
    community_id: str, group_id: str, db: Session = DbSession
) -> CommunityGroupSchema:
    """Withdraw a pending group suggestion (the ✕ in "Pending groups").

    The suggestion is NOT deleted — it's marked cancelled so the row stays with
    a "Cancelled" badge (mirrors WhatsApp).
    """
    owner_id = get_current_user_id()
    community = (
        db.query(Community)
        .filter(Community.id == community_id, Community.owner_user_id == owner_id)
        .first()
    )
    if community is None:
        raise HTTPException(status_code=404, detail="community not found")

    group = (
        db.query(CommunityGroup)
        .filter(
            CommunityGroup.id == group_id,
            CommunityGroup.community_id == community_id,
            CommunityGroup.is_suggested.is_(True),
        )
        .first()
    )
    if group is None:
        raise HTTPException(status_code=404, detail="pending group not found")

    group.is_cancelled = True
    db.commit()
    db.refresh(group)
    return _group_to_schema(group, created_by_name=community.created_by_name)

