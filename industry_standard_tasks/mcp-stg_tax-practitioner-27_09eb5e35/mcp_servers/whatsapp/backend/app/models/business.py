"""Business-specific tables — labels, quick replies, auto replies, catalog,
collections, broadcast lists."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Label(Base):
    __tablename__ = "labels"
    __table_args__ = (UniqueConstraint("owner_user_id", "name", name="uq_label_owner_name"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    color: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Hex string ("#90a841") for the dot rendered in list chips / dropdowns.
    # Decoupled from the legacy WA palette index in `color` above.
    dot_color: Mapped[str] = mapped_column(String(9), default="#90a841", nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_predefined: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ChatLabel(Base):
    __tablename__ = "chat_labels"

    chat_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("chats.id", ondelete="CASCADE"), primary_key=True
    )
    label_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("labels.id", ondelete="CASCADE"), primary_key=True
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class BroadcastListLabel(Base):
    """Join table — broadcast audiences (BroadcastList) ↔ Labels. Mirrors
    `ChatLabel` so the same label palette can tag audiences. Both sides
    cascade-delete with their owners."""

    __tablename__ = "broadcast_list_labels"

    broadcast_list_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("broadcast_lists.id", ondelete="CASCADE"),
        primary_key=True,
    )
    label_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("labels.id", ondelete="CASCADE"), primary_key=True
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class QuickReply(Base):
    __tablename__ = "quick_replies"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "shortcut", name="uq_quick_reply_shortcut"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    shortcut: Mapped[str] = mapped_column(String(25), nullable=False)
    message_text: Mapped[str] = mapped_column(String(500), nullable=False)
    media_attachment_url: Mapped[Optional[str]] = mapped_column(String(2048))
    keyword_tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class AutoReply(Base):
    __tablename__ = "auto_replies"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "type", name="uq_auto_reply_owner_type"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    message_text: Mapped[str] = mapped_column(String(1024), nullable=False)
    schedule: Mapped[str] = mapped_column(String(32), default="always", nullable=False)
    custom_schedule: Mapped[Optional[dict]] = mapped_column(JSON)
    recipients: Mapped[str] = mapped_column(String(32), default="everyone", nullable=False)
    recipient_chat_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "retailer_id", name="uq_product_retailer"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    retailer_id: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    price: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sale_price: Mapped[Optional[int]] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    image_urls: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    availability: Mapped[str] = mapped_column(String(32), default="in stock", nullable=False)
    condition: Mapped[str] = mapped_column(String(16), default="new", nullable=False)
    visibility: Mapped[str] = mapped_column(String(16), default="published", nullable=False)
    link: Mapped[Optional[str]] = mapped_column(String(2000))
    category: Mapped[Optional[str]] = mapped_column(String(200))
    brand: Mapped[Optional[str]] = mapped_column(String(120))
    # "Country of origin" picker on the add-item form (India-first list).
    country_of_origin: Mapped[Optional[str]] = mapped_column(String(80))
    # Importer information — surfaced on the add-item form when the country of
    # origin is foreign (Indian law requires importer details for imported
    # goods). All optional; `importer_not_applicable` marks a service / non-
    # physical good (hides the address fields).
    importer_not_applicable: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    importer_name: Mapped[Optional[str]] = mapped_column(String(200))
    importer_address_line1: Mapped[Optional[str]] = mapped_column(String(300))
    importer_address_line2: Mapped[Optional[str]] = mapped_column(String(300))
    importer_city: Mapped[Optional[str]] = mapped_column(String(120))
    importer_region: Mapped[Optional[str]] = mapped_column(String(120))
    importer_country: Mapped[Optional[str]] = mapped_column(String(80))
    importer_zip: Mapped[Optional[str]] = mapped_column(String(20))
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class Collection(Base):
    __tablename__ = "collections"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="ACTIVE", nullable=False)


class CollectionProduct(Base):
    __tablename__ = "collection_products"

    collection_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("collections.id", ondelete="CASCADE"), primary_key=True
    )
    product_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("products.id", ondelete="CASCADE"), primary_key=True
    )


class BroadcastList(Base):
    __tablename__ = "broadcast_lists"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    # Mute audience-conv notifications. Mirrors `chats.muted_until` — null =
    # not muted, far-future (year > 9000) = muted indefinitely. The audience
    # owner controls this; the recipients see nothing different.
    muted_until: Mapped[Optional[datetime]] = mapped_column(DateTime)
    # Archive flag — surfaces the audience row under the chats sidebar's
    # "Archived" section instead of the main list. Mirrors `chats.archived`.
    archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class BroadcastListMember(Base):
    __tablename__ = "broadcast_list_members"

    broadcast_list_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("broadcast_lists.id", ondelete="CASCADE"), primary_key=True
    )
    chat_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("chats.id", ondelete="CASCADE"), primary_key=True
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class Broadcast(Base):
    """A sent broadcast campaign — one row per "Create broadcast" send. Powers
    the "Broadcasts" tab's history. The audience name + recipient count are
    snapshotted at send time so the row survives later audience edits/deletes."""

    __tablename__ = "broadcasts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Keep the campaign row even if the audience is later deleted.
    broadcast_list_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("broadcast_lists.id", ondelete="SET NULL")
    )
    audience_name: Mapped[str] = mapped_column(String(100), nullable=False)
    # Optional user-set display title shown in place of "Created on …" in the
    # broadcast-details hero. Null = use the default "Created on <date>" label.
    name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    # Optional CTA button payload ({type, text, value}); null when none.
    button_json: Mapped[Optional[dict]] = mapped_column(JSON)
    # Optional image / document attachment (base64 data URL or path). Persisted
    # so the AudienceConversationView can re-render the full broadcast bubble
    # after send.
    attachment_url: Mapped[Optional[str]] = mapped_column(Text)
    # "image" | "document" — drives the kind of MessageMedia row created per
    # recipient at send time, and how the audience-conv feed renders the
    # bubble (image preview vs document chip). Defaults to image when null.
    attachment_kind: Mapped[Optional[str]] = mapped_column(String(16))
    # Document file name (e.g. "scaler_task_quality_feedback.pdf"). Only
    # populated for ``attachment_kind == "document"``.
    attachment_name: Mapped[Optional[str]] = mapped_column(String(255))
    # When non-null, the broadcast bubble shows a star next to its timestamp
    # in AudienceConversationView and the row is surfaced in the global
    # Starred messages sidebar. Ordered by `starred_at desc` there.
    starred_at: Mapped[Optional[datetime]] = mapped_column(DateTime, index=True)
    recipient_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    # Estimated cost in minor currency units (paise) — billing is stubbed in
    # this clone (computed from a fixed per-recipient rate), not actually charged.
    estimated_cost: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    sent_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    # Whether the user has hit "Refresh" at least once on the broadcast-details
    # drawer's Performance section. When true, the Delivered / Read rate /
    # Reply rate rows expand and stick (even across page reloads / future
    # Refresh presses). Stub for a real campaign-analytics sync.
    metrics_synced: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    # Last time the user pressed Refresh on the details drawer — drives the
    # "Last synced ..." subline. Null until the first Refresh.
    metrics_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    # When set, this broadcast is a quote-reply to another broadcast — fired
    # by clicking the original's `custom_reply` CTA in the audience-conv view.
    # Per-recipient messages set their `reply_to_message_id` to the source
    # broadcast's Message in the same chat, so each recipient sees the quote.
    reply_to_broadcast_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("broadcasts.id", ondelete="SET NULL")
    )
