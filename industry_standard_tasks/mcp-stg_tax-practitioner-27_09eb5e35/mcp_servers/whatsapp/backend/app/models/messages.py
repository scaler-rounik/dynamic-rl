"""Message envelope + per-type extension tables.

``messages`` is the polymorphic base row. The payload lives in
``message_text`` (plain/rich text) or ``message_media`` (image/video/audio/
document/sticker). Interactive cards live in ``interactive_messages``.
Channel-post aggregates (view_count, reaction_counts) live in
``channel_posts``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    event,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_message_chat_timestamp", "chat_id", "timestamp"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    stanza_id: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    chat_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("chats.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender_jid: Mapped[Optional[str]] = mapped_column(String(80), index=True)
    sender_contact_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("contacts.id", ondelete="SET NULL")
    )
    from_me: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    status: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    push_name: Mapped[Optional[str]] = mapped_column(String(80))
    broadcast: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    is_forwarded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    forward_score: Mapped[Optional[int]] = mapped_column(Integer)
    # When a CHANNEL post is forwarded into another channel, snapshot the source
    # channel here so the target feed can render "Forwarded · {name}" with a
    # "View channel" CTA that opens the origin channel. Snapshot (no FK) so the
    # quote survives the source channel being deleted.
    forwarded_from_chat_id: Mapped[Optional[str]] = mapped_column(String(64))
    forwarded_from_name: Mapped[Optional[str]] = mapped_column(String(128))
    reply_to_message_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("messages.id", ondelete="SET NULL")
    )
    mentions: Mapped[Optional[list]] = mapped_column(JSON)

    deleted_for_everyone: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deleted_for_me: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    edited_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    # Set when the sender dismissed the composer's link-preview card before
    # sending — the bubble then renders without any preview, as on WhatsApp.
    link_preview_disabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    is_view_once: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    viewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    ephemeral_expiration: Mapped[Optional[int]] = mapped_column(Integer)

    pinned_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    pin_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    # Timestamp the user explicitly starred this message; NULL = not starred.
    # The Starred-messages sidebar lists rows where this is non-null, ordered
    # by starred_at descending.
    starred_at: Mapped[Optional[datetime]] = mapped_column(DateTime, index=True)
    # Receipt times for own messages — drive the "Read" / "Delivered" rows in Message
    # info. Filled by the before_insert hook below (and the mrt_001 backfill).
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    # Timestamp the user reported this message via the bubble kebab's
    # "Report" item; NULL = not reported. Pure audit field — surfaced in the
    # ChatListItem only via aggregate stats (chat.reported is the truth for
    # blocked-chat dialogs). Idempotent on the endpoint (re-report is a no-op).
    reported_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    # When non-null, this message is a per-recipient broadcast send and points
    # back to the campaign row. Lets a broadcast quote-reply resolve the
    # source broadcast's Message inside each recipient's chat.
    broadcast_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("broadcasts.id", ondelete="SET NULL"), index=True
    )

    text: Mapped[Optional["MessageText"]] = relationship(
        back_populates="message", uselist=False, cascade="all, delete-orphan"
    )
    media: Mapped[Optional["MessageMedia"]] = relationship(
        back_populates="message", uselist=False, cascade="all, delete-orphan"
    )
    interactive: Mapped[Optional["InteractiveMessage"]] = relationship(
        back_populates="message", uselist=False, cascade="all, delete-orphan"
    )
    reactions: Mapped[list["MessageReaction"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )
    channel_post: Mapped[Optional["ChannelPost"]] = relationship(
        back_populates="message", uselist=False, cascade="all, delete-orphan"
    )
    poll: Mapped[Optional["MessagePoll"]] = relationship(
        back_populates="message", uselist=False, cascade="all, delete-orphan"
    )
    event: Mapped[Optional["MessageEvent"]] = relationship(
        back_populates="message", uselist=False, cascade="all, delete-orphan"
    )
    contacts: Mapped[list["MessageContact"]] = relationship(
        back_populates="message",
        cascade="all, delete-orphan",
        order_by="MessageContact.idx",
    )
    product: Mapped[Optional["MessageProduct"]] = relationship(
        back_populates="message", uselist=False, cascade="all, delete-orphan"
    )
    cart: Mapped[Optional["MessageCart"]] = relationship(
        back_populates="message", uselist=False, cascade="all, delete-orphan"
    )
    status_reply: Mapped[Optional["MessageStatusReply"]] = relationship(
        back_populates="message", uselist=False, cascade="all, delete-orphan"
    )


class MessageText(Base):
    __tablename__ = "message_text"

    message_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    preview_title: Mapped[Optional[str]] = mapped_column(String(255))
    preview_description: Mapped[Optional[str]] = mapped_column(Text)
    preview_canonical_url: Mapped[Optional[str]] = mapped_column(String(2048))

    message: Mapped[Message] = relationship(back_populates="text")


class MessageMedia(Base):
    __tablename__ = "message_media"

    message_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True
    )
    media_type: Mapped[str] = mapped_column(String(16), nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    mimetype: Mapped[Optional[str]] = mapped_column(String(80))
    file_length: Mapped[Optional[int]] = mapped_column(Integer)
    file_name: Mapped[Optional[str]] = mapped_column(String(255))
    page_count: Mapped[Optional[int]] = mapped_column(Integer)
    caption: Mapped[Optional[str]] = mapped_column(Text)
    width: Mapped[Optional[int]] = mapped_column(Integer)
    height: Mapped[Optional[int]] = mapped_column(Integer)
    seconds: Mapped[Optional[int]] = mapped_column(Integer)
    is_animated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ptt: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    gif_playback: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # "View once" — recipient may open this media one time only. Set by the
    # sender on the photo/video preview composer.
    view_once: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=text("0")
    )

    message: Mapped[Message] = relationship(back_populates="media")


class MessageReaction(Base):
    __tablename__ = "message_reactions"

    message_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True
    )
    reactor_jid: Mapped[str] = mapped_column(String(80), primary_key=True)
    emoji: Mapped[str] = mapped_column(String(32), nullable=False)
    sender_timestamp_ms: Mapped[Optional[int]] = mapped_column(Integer)

    message: Mapped[Message] = relationship(back_populates="reactions")


class InteractiveMessage(Base):
    __tablename__ = "interactive_messages"

    message_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    header_text: Mapped[Optional[str]] = mapped_column(String(60))
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    footer_text: Mapped[Optional[str]] = mapped_column(String(60))
    list_button_text: Mapped[Optional[str]] = mapped_column(String(20))
    sections: Mapped[Optional[list]] = mapped_column(JSON)
    buttons: Mapped[Optional[list]] = mapped_column(JSON)

    message: Mapped[Message] = relationship(back_populates="interactive")


class ChannelPost(Base):
    __tablename__ = "channel_posts"

    message_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True
    )
    view_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reaction_counts: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    forward_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    message: Mapped[Message] = relationship(back_populates="channel_post")


class MessagePoll(Base):
    """The poll envelope row — one per poll message.

    `allow_multiple` distinguishes radio (single-vote) polls from checkbox
    (multi-vote) polls. Options live in `PollOption` rows, votes in `PollVote`.
    """

    __tablename__ = "message_polls"

    message_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    allow_multiple: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    message: Mapped[Message] = relationship(back_populates="poll")
    options: Mapped[list["PollOption"]] = relationship(
        back_populates="poll",
        cascade="all, delete-orphan",
        order_by="PollOption.idx",
    )


class PollOption(Base):
    """One option in a poll.

    `idx` is the display order (stable across renders). `text` is the option
    label as the author typed it.
    """

    __tablename__ = "poll_options"
    __table_args__ = (
        Index("ix_poll_options_message", "message_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    message_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("message_polls.message_id", ondelete="CASCADE"),
        nullable=False,
    )
    idx: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    poll: Mapped[MessagePoll] = relationship(back_populates="options")
    votes: Mapped[list["PollVote"]] = relationship(
        back_populates="option", cascade="all, delete-orphan"
    )


class PollVote(Base):
    """A single voter's choice on a single option.

    Composite PK (option_id, voter_jid) — a voter can hit a given option at
    most once. Multi-select polls produce multiple rows for the same voter
    across different options; single-select polls produce exactly one.
    """

    __tablename__ = "poll_votes"

    option_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("poll_options.id", ondelete="CASCADE"),
        primary_key=True,
    )
    voter_jid: Mapped[str] = mapped_column(String(80), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    option: Mapped[PollOption] = relationship(back_populates="votes")


class MessageEvent(Base):
    """The event envelope row — one per event message.

    Mirrors poll's 1:1 relationship to ``Message``. RSVP tracking is intentionally
    omitted for now; the renderer shows the sender as the lone attendee.
    """

    __tablename__ = "message_events"

    message_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    starts_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    location: Mapped[Optional[str]] = mapped_column(String(255))
    # When true, the event card shows a "WhatsApp call link" affordance.
    call_link: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # "voice" or "video" — only meaningful when call_link=true.
    call_type: Mapped[Optional[str]] = mapped_column(String(8))
    # When true, RSVPs require organiser approval before being marked going.
    require_approval: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    # Once set, the bubble renders greyed-out with an "Event cancelled" rail
    # in place of "Edit event". Independent of message.deleted_for_everyone.
    is_cancelled: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    message: Mapped[Message] = relationship(back_populates="event")


class MessageContact(Base):
    """One shared-contact row attached to a "contact" message.

    A single share action with N contacts creates one ``Message`` with N
    ``MessageContact`` rows (idx 0..N-1), so the bubble can render the
    consolidated "X and N other contact" layout. Stores a snapshot of the
    contact's display info at send time so the bubble keeps rendering even
    if the original contact is later renamed or removed.
    """

    __tablename__ = "message_contacts"

    message_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("messages.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # Display order within the message — 0 is the headline name in the bubble.
    idx: Mapped[int] = mapped_column(Integer, primary_key=True)
    # JID of the contact being shared (the card's "subject"), not the sender.
    contact_jid: Mapped[Optional[str]] = mapped_column(String(80))
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    phone_e164: Mapped[Optional[str]] = mapped_column(String(32))
    profile_picture_url: Mapped[Optional[str]] = mapped_column(String(512))

    message: Mapped[Message] = relationship(back_populates="contacts")


class MessageProduct(Base):
    """A catalogue-item attachment on a "product" message.

    One row per message; multi-pick sends create one ``Message`` (and one
    ``MessageProduct``) per product, mirroring live WhatsApp's behaviour of
    sending each product as its own bubble. The product is referenced by
    foreign key — hidden / renamed / re-priced items reflect immediately
    when the bubble is re-rendered.
    """

    __tablename__ = "message_products"

    message_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("messages.id", ondelete="CASCADE"),
        primary_key=True,
    )
    product_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    message: Mapped[Message] = relationship(back_populates="product")


class MessageCart(Base):
    """A "cart sent" message — the user's shopping cart shared as one bubble.

    Stores a snapshot of the cart at send time (item count, estimated total,
    line items). Snapshots are kept on the message itself so price/product
    edits AFTER sending don't mutate what the recipient saw.
    """

    __tablename__ = "message_carts"

    message_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("messages.id", ondelete="CASCADE"),
        primary_key=True,
    )
    item_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Total estimated price in minor currency units (paise/cents).
    total_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    # JSON list of {product_id, name, price, sale_price, currency, image_url,
    # quantity} — frozen snapshot taken at send time.
    items: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    message: Mapped[Message] = relationship(back_populates="cart")


class MessageStatusReply(Base):
    """Snapshot of the status (story) a message is replying to.

    When the user replies to a contact's status from the viewer, the reply
    becomes an ordinary text message in the 1:1 chat carrying this denormalised
    snapshot of the quoted status (author, type, thumbnail, text). Snapshotting
    keeps the quote rendering correct even after the status expires/is deleted.
    """

    __tablename__ = "message_status_replies"

    message_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("messages.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # The originating status id — kept for reference; the snapshot below is the
    # source of truth so the quote survives status expiry.
    status_id: Mapped[Optional[str]] = mapped_column(String(64))
    author_name: Mapped[str] = mapped_column(String(255), nullable=False)
    # "text" | "image" | "video"
    status_type: Mapped[str] = mapped_column(String(10), nullable=False)
    thumbnail_url: Mapped[Optional[str]] = mapped_column(String(2048))
    # Text-status content, or a media status's caption (may be null).
    status_text: Mapped[Optional[str]] = mapped_column(Text)

    message: Mapped[Message] = relationship(back_populates="status_reply")


@event.listens_for(Message, "before_insert")
def _stamp_receipts(_mapper: object, _connection: object, target: Message) -> None:
    """Own messages are delivered + read instantly in this single-user clone
    (status is written as 4), so stamp the receipt times at insert."""
    if not target.from_me or target.type == "system":
        return
    ts = target.timestamp or datetime.utcnow()
    if target.status >= 3 and target.delivered_at is None:
        target.delivered_at = ts
    if target.status >= 4 and target.read_at is None:
        target.read_at = ts
