"""Community + community-group models.

A ``communities`` row is a WhatsApp Community — a named umbrella that bundles an
announcement group plus several member groups. ``community_groups`` holds every
group that belongs to a community (the announcement group, the groups the owner
is a member of, and the groups they can still join). A community group may point
at a real ``chats`` row via ``chat_id`` (so it can open as a conversation) but
the row also carries its own preview/member-count fields so the Communities list
renders without requiring a backing chat.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Community(Base):
    __tablename__ = "communities"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    profile_picture_url: Mapped[Optional[str]] = mapped_column(String(512))
    # Shown in the Community-info footer ("Created by <name>, <when>").
    created_by_name: Mapped[Optional[str]] = mapped_column(String(128))
    # Display order in the Communities list (ascending).
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # False once the user exits the community (⋮ → Exit community). The community
    # drops out of the Communities list, but its announcement chat survives so it
    # can still be previewed with a read-only "You're no longer a member." footer.
    # "Exit and delete for me" hard-deletes the row instead of flipping this.
    is_member: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("1"), nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    groups: Mapped[list["CommunityGroup"]] = relationship(
        back_populates="community",
        cascade="all, delete-orphan",
        order_by="CommunityGroup.sort_order",
    )
    admins: Mapped[list["CommunityAdmin"]] = relationship(
        back_populates="community",
        cascade="all, delete-orphan",
        order_by="CommunityAdmin.sort_order",
    )
    members: Mapped[list["CommunityMember"]] = relationship(
        back_populates="community",
        cascade="all, delete-orphan",
        order_by="CommunityMember.sort_order",
    )


class CommunityGroup(Base):
    __tablename__ = "community_groups"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    community_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("communities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Optional link to a real chat (for opening the group as a conversation).
    chat_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("chats.id", ondelete="SET NULL"), index=True
    )

    name: Mapped[str] = mapped_column(String(128), nullable=False)
    profile_picture_url: Mapped[Optional[str]] = mapped_column(String(512))
    # Optional description — captured for "Create new group" suggestions and
    # surfaced in the "Pending groups" panel.
    description: Mapped[Optional[str]] = mapped_column(String(512))

    # The single pinned "Announcements" group at the top of a community.
    is_announcement: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # True → "Groups you're in" (and the announcement group); False → "Groups you can join".
    is_member: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # True → the signed-in user suggested this group and it's awaiting admin
    # approval ("Groups you suggested" / "N pending group").
    is_suggested: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    # True once the user withdraws a pending suggestion — the row stays but
    # renders a "Cancelled" badge instead of the ✕ (mirrors WhatsApp).
    is_cancelled: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    member_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Preview line shown for member groups (mirrors a chat's last message).
    last_message_preview: Mapped[Optional[str]] = mapped_column(String(256))
    last_message_sender_prefix: Mapped[Optional[str]] = mapped_column(String(64))
    last_activity_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    unread_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    community: Mapped[Community] = relationship(back_populates="groups")


class CommunityAdmin(Base):
    """An admin of a community — listed in the "Message community admin" sheet
    on the read-only Announcements group."""

    __tablename__ = "community_admins"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    community_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("communities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[Optional[str]] = mapped_column(String(128))
    phone_e164: Mapped[Optional[str]] = mapped_column(String(20))
    about: Mapped[Optional[str]] = mapped_column(String(256))
    profile_picture_url: Mapped[Optional[str]] = mapped_column(String(512))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    community: Mapped[Community] = relationship(back_populates="admins")


class CommunityMember(Base):
    """A member shown in the Community-info "Community members" list."""

    __tablename__ = "community_members"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    community_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("communities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[Optional[str]] = mapped_column(String(128))
    about: Mapped[Optional[str]] = mapped_column(String(256))
    profile_picture_url: Mapped[Optional[str]] = mapped_column(String(512))
    # "owner" → "Community owner" badge; "admin"/"member" → no badge.
    role: Mapped[str] = mapped_column(
        String(16), default="member", server_default=text("'member'"), nullable=False
    )
    # The signed-in user — rendered as "You".
    is_self: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )

    community: Mapped[Community] = relationship(back_populates="members")
