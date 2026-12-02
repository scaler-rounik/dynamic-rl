"""Chat + group/channel extension models.

A ``chats`` row is the polymorphic anchor. When ``chat.type='group'`` there's
a matching ``group_info`` row plus ``group_members``; ``chat.type='channel'``
adds ``channel_info``. Individual chats just join to ``contacts`` via
``contact_id``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Chat(Base):
    __tablename__ = "chats"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "jid", name="uq_chat_owner_jid"),
        Index(
            "ix_chat_owner_archived_activity",
            "owner_user_id",
            "is_archived",
            "last_activity_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    jid: Mapped[Optional[str]] = mapped_column(String(80), index=True)
    type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    title: Mapped[Optional[str]] = mapped_column(String(128))
    description: Mapped[Optional[str]] = mapped_column(String(512))
    profile_picture_url: Mapped[Optional[str]] = mapped_column(String(512))

    contact_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("contacts.id", ondelete="SET NULL"), index=True
    )

    last_message_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("messages.id", ondelete="SET NULL", use_alter=True), index=True
    )
    last_message_preview: Mapped[Optional[str]] = mapped_column(String(256))
    last_activity_at: Mapped[Optional[datetime]] = mapped_column(DateTime, index=True)

    unread_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unread_mention_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    marked_unread: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    read_only: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    pin_order: Mapped[Optional[int]] = mapped_column(Integer)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    muted_until: Mapped[Optional[datetime]] = mapped_column(DateTime)

    draft_text: Mapped[Optional[str]] = mapped_column(Text)
    draft_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    # Per-chat "Add notes about your customer." — owner-private; never sent to peers.
    notes: Mapped[Optional[str]] = mapped_column(Text)
    notes_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    ephemeral_duration: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # True once the signed-in user has reported this group (or contact) to
    # WhatsApp. Set by POST /chats/{id}/report; surfaced as a "Thank you for
    # reporting" toast — no extra UI state on the chat row itself.
    reported: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    group_info: Mapped[Optional["GroupInfo"]] = relationship(
        back_populates="chat",
        uselist=False,
        cascade="all, delete-orphan",
        foreign_keys="GroupInfo.chat_id",
    )
    channel_info: Mapped[Optional["ChannelInfo"]] = relationship(
        back_populates="chat",
        uselist=False,
        cascade="all, delete-orphan",
        foreign_keys="ChannelInfo.chat_id",
    )


class GroupInfo(Base):
    __tablename__ = "group_info"

    chat_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("chats.id", ondelete="CASCADE"), primary_key=True
    )
    subject: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    is_announcement: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    who_can_send_messages: Mapped[str] = mapped_column(String(10), default="all", nullable=False)
    who_can_edit_info: Mapped[str] = mapped_column(String(10), default="all", nullable=False)
    who_can_add_members: Mapped[str] = mapped_column(String(10), default="all", nullable=False)
    approve_new_members: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    invite_via_link_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # The group-invite link code — stable until an admin resets it.
    invite_code: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    # "Members can: Send message history" — past messages may be shared with new members.
    send_message_history: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ephemeral_duration: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    member_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    chat: Mapped[Chat] = relationship(back_populates="group_info")
    members: Mapped[list["GroupMember"]] = relationship(
        back_populates="group", cascade="all, delete-orphan"
    )


class GroupMember(Base):
    __tablename__ = "group_members"
    __table_args__ = (
        UniqueConstraint("chat_id", "user_jid", name="uq_group_member"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    chat_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("group_info.chat_id", ondelete="CASCADE"), nullable=False
    )
    user_jid: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(16), default="member", nullable=False)
    joined_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    member_tag: Mapped[Optional[str]] = mapped_column(String(30))

    group: Mapped[GroupInfo] = relationship(back_populates="members")


class GroupMemberEvent(Base):
    """Audit log row for "View member changes" — captures additions, removals,
    and self-exits with a snapshot of the affected person's name and avatar so
    the drawer can render them even after the underlying contact/group_member
    row is gone."""

    __tablename__ = "group_member_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    chat_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("chats.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_jid: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    # "added" | "removed" | "left" — keep flexible so future actions slot in.
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    # Frozen display fields so the row keeps rendering even if the user is no
    # longer a contact / no longer in the group.
    name_snapshot: Mapped[Optional[str]] = mapped_column(String(128))
    photo_snapshot: Mapped[Optional[str]] = mapped_column(String(512))
    happened_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )


class ChannelInfo(Base):
    __tablename__ = "channel_info"

    chat_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("chats.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    state: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    visibility: Mapped[str] = mapped_column(String(10), default="public", nullable=False)
    reactions_mode: Mapped[str] = mapped_column(String(10), default="all", nullable=False)
    follower_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # "Insights for last 30 days → Net follows" (owned channels).
    net_follows_30d: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # True when the signed-in user created/owns this channel (vs. a channel they
    # only follow). Owned channels show the update composer + "Start growing"
    # state; followed channels are read-only.
    is_owner: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    # True when the signed-in user follows this channel. Followed (or owned)
    # channels appear in the Channels list; not-followed channels live in
    # Discover and are still viewable read-only with a "Follow" header button.
    is_following: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("1"), nullable=False
    )

    # ── Discover directory ("Find channels") fields ──
    # Directory category key (entertainment / sports / news / lifestyle /
    # people / business / organizations). Null for channels not surfaced in the
    # directory (e.g. user-created ones).
    category: Mapped[Optional[str]] = mapped_column(String(32), index=True)
    # Drives the "Most active" filter — a relative activity ranking.
    activity_score: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    # Surfaced in the top "Explore channels" featured row (and floats first in
    # the default "Explore" filter order).
    is_featured: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    # Country/region the channel belongs to — backs the "Region" filter on the
    # Find-channels directory (default "India"). Null for non-directory channels.
    region: Mapped[Optional[str]] = mapped_column(String(64), index=True)

    chat: Mapped[Chat] = relationship(back_populates="channel_info")


class ChannelAdminInvite(Base):
    """A pending (or accepted) channel-admin invitation.

    Created when an owner invites a contact to be an admin of their channel.
    ``status`` is "invited" until accepted ("admin"); this clone has no accept
    flow, so invites stay "invited" and surface in the "N invited" section of
    Channel info with a Revoke option.
    """

    __tablename__ = "channel_admin_invites"
    __table_args__ = (UniqueConstraint("chat_id", "contact_id", name="uq_chan_admin_invite"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    chat_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("chats.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), default="invited", nullable=False)
    # The invite message sent into the invited contact's 1:1 chat. Lets that
    # specific bubble derive whether *its* invite is still active — a re-invite
    # makes a new row+message, so older bubbles stay "Invite expired".
    message_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
