"""Pydantic schemas for the WhatsApp domain API."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Allowed "Coverage area" radii (miles) — mirrors web.whatsapp.com's dropdown.
COVERAGE_RADIUS_MILES: frozenset[int] = frozenset({1, 5, 10, 20, 30, 50, 100})


def _utc_isoformat(dt: datetime) -> str:
    """Always emit datetimes with an explicit UTC marker.

    Our DB stores naive UTC (``datetime.utcnow()``). Without a marker the
    browser's ``new Date(iso)`` interprets the string as LOCAL time, which
    silently shifts every clock the UI renders. Stamping ``Z`` (or +00:00)
    makes downstream IST formatters render the correct wall-clock time
    for any viewer.
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


class _Base(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        # Pydantic v2 accepts json_encoders for back-compat. We use it as the
        # central place to enforce UTC-marked datetimes across every schema
        # that inherits from this base.
        json_encoders={datetime: _utc_isoformat},
    )


# India "Business details" customer-care phone format. WhatsApp rejects bare
# local numbers ("Incorrect phone number format") and requires an international
# +<country code> prefix; we accept "+" then 8–15 digits (spaces ignored).
_PHONE_RE = re.compile(r"\+\d{8,15}")
_PHONE_ERROR = "Incorrect phone number format"


def _validate_phone(value: Optional[str]) -> Optional[str]:
    """Reject anything that is not an international (+countrycode) phone number."""
    if value is None:
        return None
    if value.strip() == "":
        return None
    if not _PHONE_RE.fullmatch(value.replace(" ", "")):
        raise ValueError(_PHONE_ERROR)
    return value


# ─── User / Owner ────────────────────────────────────────────────────────────


class BusinessProfileSchema(_Base):
    vertical: str
    categories: list[str] = []
    description: Optional[str] = None
    email: Optional[str] = None
    websites: list[str] = []
    street: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    postal_code: Optional[str] = None
    country: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    # "Coverage area" radius in miles (1 = "< 1 MI" … 100 = "100+ MI"); None = "Exact location".
    coverage_radius_miles: Optional[int] = None
    hours_mode: str
    hours_schedule: dict[str, Any] = {}
    timezone: str
    is_official_business_account: bool
    cover_photo_url: Optional[str] = None
    # India "Business details" compliance fields (gate adding catalogue items).
    legal_name: Optional[str] = None
    business_type: Optional[str] = None
    customer_care_phone: Optional[str] = None
    customer_care_landline: Optional[str] = None
    customer_care_email: Optional[str] = None
    grievance_officer_name: Optional[str] = None
    grievance_officer_phone: Optional[str] = None
    grievance_officer_landline: Optional[str] = None
    grievance_officer_email: Optional[str] = None
    # Derived on the ORM model: True once the required fields above are filled.
    business_details_complete: bool = False


class BusinessProfileUpdate(BaseModel):
    """PATCH body for the business profile — serves both the catalogue "Business
    details" compliance form (inline per-field saves) and the "Business profile"
    editor (batch save). All fields optional; only those sent are updated."""

    model_config = ConfigDict(extra="forbid")

    legal_name: Optional[str] = Field(
        default=None,
        max_length=200,
        description="Registered legal name of the business.",
        examples=["Acme Retail Pvt Ltd"],
    )
    business_type: Optional[str] = Field(
        default=None,
        max_length=80,
        description="Business registration type (e.g. registered vs. not registered).",
        examples=["Other (Not registered business)"],
    )
    customer_care_phone: Optional[str] = Field(
        default=None,
        max_length=20,
        description="Customer-care mobile number in international (+countrycode) format.",
    )
    customer_care_landline: Optional[str] = Field(
        default=None,
        max_length=20,
        description="Customer-care landline number in international (+countrycode) format.",
    )
    customer_care_email: Optional[str] = Field(
        default=None,
        max_length=128,
        description="Customer-care contact email address.",
        examples=["care@acme.example"],
    )
    grievance_officer_name: Optional[str] = Field(
        default=None,
        max_length=200,
        description="Name of the grievance officer (Indian IT-rules requirement).",
    )
    grievance_officer_phone: Optional[str] = Field(
        default=None,
        max_length=20,
        description="Grievance officer mobile number in international (+countrycode) format.",
    )
    grievance_officer_landline: Optional[str] = Field(
        default=None,
        max_length=20,
        description="Grievance officer landline number in international (+countrycode) format.",
    )
    grievance_officer_email: Optional[str] = Field(
        default=None,
        max_length=128,
        description="Grievance officer contact email address.",
        examples=["grievance@acme.example"],
    )
    street: Optional[str] = Field(default=None, max_length=256, description="Business street address.")
    city: Optional[str] = Field(default=None, max_length=80, description="Business city.")
    state: Optional[str] = Field(default=None, max_length=80, description="Business state/region.")
    postal_code: Optional[str] = Field(default=None, max_length=20, description="Business postal code.")
    country: Optional[str] = Field(default=None, max_length=80, description="Business country.")
    # ── Profile-visible fields (the "Business profile" editor) ──
    vertical: Optional[str] = Field(
        default=None,
        max_length=40,
        description="Primary business category/vertical shown on the profile.",
        examples=["Retail"],
    )
    categories: Optional[list[str]] = Field(
        default=None,
        description="Up to 3 business categories shown on the profile (the picker selection).",
        examples=[["Bakery", "Coffee shop"]],
    )
    description: Optional[str] = Field(
        default=None,
        max_length=512,
        description="Short business description shown on the profile.",
        examples=["Handmade jewellery and accessories."],
    )
    email: Optional[str] = Field(
        default=None,
        max_length=128,
        description="Public contact email shown on the profile.",
        examples=["hello@acme.example"],
    )
    websites: Optional[list[str]] = Field(
        default=None,
        description="Public website URLs (WhatsApp allows up to 2).",
        examples=[["acme.example"]],
    )
    hours_mode: Optional[Literal["always_open", "appointment_only", "custom_hours"]] = Field(
        default=None,
        description="Business-hours mode: open 24h, by appointment, or a custom weekly schedule.",
        examples=["custom_hours"],
    )
    hours_schedule: Optional[dict[str, Any]] = Field(
        default=None,
        description=(
            "Weekly hours keyed by 3-letter weekday (mon..sun); each value is a list of "
            "{open, close} 24h 'HH:MM' intervals. Used when hours_mode is 'custom_hours'."
        ),
        examples=[{"mon": [{"open": "09:00", "close": "18:00"}]}],
    )
    timezone: Optional[str] = Field(
        default=None,
        max_length=40,
        description="IANA timezone for the business hours.",
        examples=["Asia/Kolkata"],
    )
    cover_photo_url: Optional[str] = Field(
        default=None,
        description="Cover photo as a base64 data-URL or asset path.",
        examples=["data:image/jpeg;base64,/9j/4AAQ..."],
    )
    coverage_radius_miles: Optional[int] = Field(
        default=None,
        description=(
            "Coverage area radius in miles from WhatsApp's fixed list "
            "(1 = '< 1 MI', 5, 10, 20, 30, 50, 100 = '100+ MI'); null = 'Exact location'."
        ),
        examples=[5],
    )

    @field_validator("coverage_radius_miles")
    @classmethod
    def _check_coverage(cls, value: Optional[int]) -> Optional[int]:
        if value is None:
            return None
        if value not in COVERAGE_RADIUS_MILES:
            raise ValueError("coverage_radius_miles must be one of 1, 5, 10, 20, 30, 50, 100")
        return value

    @field_validator(
        "customer_care_phone",
        "customer_care_landline",
        "grievance_officer_phone",
        "grievance_officer_landline",
    )
    @classmethod
    def _check_phone(cls, value: Optional[str]) -> Optional[str]:
        return _validate_phone(value)

    @field_validator("websites")
    @classmethod
    def _check_websites(cls, value: Optional[list[str]]) -> Optional[list[str]]:
        if value is None:
            return None
        cleaned = [w.strip() for w in value if w and w.strip()]
        if len(cleaned) > 2:
            raise ValueError("At most 2 websites are allowed")
        return cleaned

    @field_validator("categories")
    @classmethod
    def _check_categories(cls, value: Optional[list[str]]) -> Optional[list[str]]:
        if value is None:
            return None
        cleaned: list[str] = []
        for c in value:
            name = c.strip()
            if name and name not in cleaned:
                cleaned.append(name)
        if len(cleaned) > 3:
            raise ValueError("At most 3 categories are allowed")
        return cleaned

    @field_validator("hours_schedule")
    @classmethod
    def _check_hours_schedule(
        cls, value: Optional[dict[str, Any]]
    ) -> Optional[dict[str, Any]]:
        if value is None:
            return None
        valid_days = {"mon", "tue", "wed", "thu", "fri", "sat", "sun"}
        time_re = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
        for day, intervals in value.items():
            if day not in valid_days:
                raise ValueError(f"Invalid day key '{day}' in hours_schedule")
            if not isinstance(intervals, list):
                raise ValueError(f"hours_schedule['{day}'] must be a list of intervals")
            for iv in intervals:
                if not isinstance(iv, dict) or "open" not in iv or "close" not in iv:
                    raise ValueError(f"Each {day} interval needs 'open' and 'close'")
                if not time_re.match(str(iv["open"])) or not time_re.match(str(iv["close"])):
                    raise ValueError(f"{day} interval times must be 'HH:MM' (24h)")
        return value


class AccountProfileUpdate(BaseModel):
    """PATCH body for the owner's account-level profile fields edited from the
    Business profile screen — the display name and avatar. Both optional."""

    model_config = ConfigDict(extra="forbid")

    verified_name: Optional[str] = Field(
        default=None,
        max_length=80,
        description="Business display name shown on the profile and to contacts.",
        examples=["Acme Retail"],
    )
    profile_picture_url: Optional[str] = Field(
        default=None,
        description="Profile avatar as a base64 data-URL or asset path.",
        examples=["data:image/jpeg;base64,/9j/4AAQ..."],
    )
    about: Optional[str] = Field(
        default=None,
        max_length=139,
        description="The account's 'About' text shown on the business profile.",
        examples=["Handcrafted with love since 2020."],
    )


class UserSchema(_Base):
    id: str
    jid: str
    phone_e164: Optional[str] = None
    push_name: Optional[str] = None
    about: Optional[str] = None
    profile_picture_url: Optional[str] = None
    is_business: bool
    verified_name: Optional[str] = None
    is_verified: bool
    business_profile: Optional[BusinessProfileSchema] = None


# ─── Label ───────────────────────────────────────────────────────────────────


class LabelSchema(_Base):
    id: str
    name: str
    color: int
    dot_color: str
    position: int
    is_predefined: bool


# ─── Contact ─────────────────────────────────────────────────────────────────


class ContactSchema(_Base):
    id: str
    jid: str
    phone_e164: Optional[str] = None
    # 2-letter ISO ("US", "CA") of the country selected when this contact was
    # created/edited. Lets the Edit-contact form re-display the exact country
    # the user picked instead of guessing from the dial prefix (which is
    # ambiguous: +1 covers US, CA, DO, PR, etc.).
    country_iso: Optional[str] = None
    saved_name: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    push_name: Optional[str] = None
    about: Optional[str] = None
    profile_picture_url: Optional[str] = None
    is_business: bool
    is_verified: bool
    is_blocked: bool
    is_my_contact: bool


# ─── Chat list item ──────────────────────────────────────────────────────────


class GroupSummary(_Base):
    subject: str
    member_count: int
    is_announcement: bool
    who_can_send_messages: str
    who_can_edit_info: str = "all"
    who_can_add_members: str = "all"
    approve_new_members: bool = False
    invite_via_link_enabled: bool = False
    send_message_history: bool = False
    # Disappearing-messages window in seconds (0 = off, 86400 = 24h,
    # 604800 = 7d, 7776000 = 90d). Mirrors `group_info.ephemeral_duration`.
    ephemeral_duration: int = 0
    # Role of the signed-in user within this group ("owner" for super_admin,
    # "admin" for admin, "member" otherwise). Null if not a member.
    my_role: Optional[Literal["owner", "admin", "member"]] = None
    # JIDs of every group member. Used by the sidebar search to compute
    # "Groups in common" — groups that contain a contact matching the query.
    member_jids: list[str] = []


class ChannelSummary(_Base):
    name: str
    is_verified: bool
    follower_count: int
    # Owner-only insights (last 30 days). Reached = sum of post views; net
    # follows is a stored per-channel figure. Both 0 for channels you don't own.
    accounts_reached_30d: int = 0
    net_follows_30d: int = 0
    # Channel description (shown in the Channel info panel; nullable).
    description: Optional[str] = None
    # "all" | "default" | "none" — which reactions followers may send (admin
    # Channel settings → "Which reactions can followers send").
    reactions_mode: Literal["all", "default", "none"] = "all"
    # True when the signed-in user owns this channel (created it). Drives the
    # owner-only update composer + "Start growing" empty state on the frontend.
    is_owner: bool = False
    # True when the signed-in user follows this channel. Drives bell (followed)
    # vs. Follow button (not followed) in the channel header.
    is_following: bool = True


class CommunityRefSchema(_Base):
    """Minimal community context attached to a chat row when the chat is a
    group inside a community. Member groups → stacked-avatar + community-name
    line above the title; announcement groups → routed to the community
    announcement view on click (no stacked decoration)."""

    id: str
    name: str
    profile_picture_url: Optional[str] = None
    # True when this chat is the community's announcement group. The frontend
    # opens it with the announcement header (community name + "Announcements"
    # subtitle + read-only footer) and skips the stacked-avatar row treatment.
    is_announcement: bool = False
    # False once the user has exited the owning community (⋮ → Exit community).
    # The announcement chat then renders a read-only "You're no longer a member."
    # footer instead of the admin-only composer.
    is_member: bool = True


class ChatListItem(_Base):
    id: str
    type: Literal["individual", "group", "channel", "community", "broadcast", "status"]
    # Underlying JID — useful for spotting the self-chat (jid == owner.jid)
    # when there's no Contact row tying the chat back to a profile.
    jid: Optional[str] = None
    title: str  # resolved display name (contact saved/push name OR group/channel title)
    profile_picture_url: Optional[str] = None
    avatar_initials: Optional[str] = None
    last_message_preview: Optional[str] = None
    last_message_sender_prefix: Optional[str] = None
    last_message_status: Optional[str] = None  # "delivered" | "read" | "sent"
    last_message_from_me: bool = False
    last_message_type: Optional[str] = None
    last_activity_at: Optional[datetime] = None
    # Used by the group drawer footer ("Group created by you, ...").
    created_at: Optional[datetime] = None
    unread_count: int = 0
    unread_mention_count: int = 0
    marked_unread: bool = False
    is_favorite: bool = False
    is_pinned: bool = False
    pin_order: Optional[int] = None
    is_archived: bool = False
    is_muted: bool = False
    muted_until: Optional[datetime] = None
    # Disappearing-messages window in seconds (0 = off, 86400 = 24h, 604800 = 7d,
    # 7776000 = 90d). Mirrors the per-chat `chats.ephemeral_duration` column so
    # individual chats (no group) expose the same setting groups already do.
    ephemeral_duration: int = 0
    notes: Optional[str] = None
    notes_updated_at: Optional[datetime] = None
    has_draft: bool = False
    draft_text: Optional[str] = None
    contact: Optional[ContactSchema] = None
    group: Optional[GroupSummary] = None
    channel: Optional[ChannelSummary] = None
    # Populated only when this chat is a group inside a community — the
    # sidebar row then renders the community name + a second stacked avatar.
    community: Optional[CommunityRefSchema] = None
    label_ids: list[str] = []


# ─── Channel discover directory ("Find channels") ─────────────────────────────


# Sort orders for the directory filter chips.
ChannelDirectoryFilter = Literal["explore", "active", "popular", "new"]


class ChannelDirectoryItem(_Base):
    """One channel row in the "Find channels" directory / category listing."""

    id: str  # the chat id — POST /chats/{id}/follow targets this
    name: str
    is_verified: bool
    follower_count: int
    profile_picture_url: Optional[str] = None
    category: Optional[str] = None
    is_following: bool = False


class ChannelDirectorySection(_Base):
    """A titled group of channels on the directory landing page."""

    key: str
    title: str
    # Secondary line under the title (e.g. "Across all categories"). Optional.
    subtitle: Optional[str] = None
    channels: list[ChannelDirectoryItem] = []


class ChannelDirectoryResponse(_Base):
    """GET /channels/directory — the grouped landing layout."""

    sections: list[ChannelDirectorySection] = []


class ChannelAdminInviteSchema(_Base):
    """A pending channel-admin invite (one row in the "N invited" section)."""

    id: str
    status: Literal["invited", "admin"] = "invited"
    contact: ContactSchema
    # The invited contact's 1:1 chat id — where the invite message bubble lives.
    # Lets that bubble derive its own revoked state from this list (the invite
    # disappears from the list once revoked, from either revoke entry point).
    contact_chat_id: Optional[str] = None
    # The invite message's id, so a specific bubble can match itself precisely
    # (a re-invite to the same contact is a new row+message; older bubbles must
    # stay "Invite expired" rather than flip back when the slot is reused).
    message_id: Optional[str] = None


class ChannelAdminInviteCreate(_Base):
    """POST /channels/{chat_id}/admin-invites — the contacts being invited."""

    contact_ids: list[str]
    # Optional contact_id → invite message id, captured when the frontend posts
    # the invite bubble into each contact's chat. Stored on the invite row so a
    # later revoke can pin the exact bubble to "Invite expired".
    message_ids: dict[str, str] = {}


# ─── Community ───────────────────────────────────────────────────────────────


class CommunityGroupSchema(_Base):
    """One group inside a community — the announcement group, a group the owner
    is in, or a group they can still join."""

    id: str
    name: str
    profile_picture_url: Optional[str] = None
    avatar_initials: Optional[str] = None
    # Optional description — shown for "Create new group" suggestions in the
    # "Pending groups" panel.
    description: Optional[str] = None
    is_announcement: bool = False
    is_member: bool = False
    is_suggested: bool = False
    is_cancelled: bool = False
    # Mirrors the backing chat's mute state — drives the muted-bell glyph on the
    # community sidebar row (computed from Chat.muted_until, not stored here).
    is_muted: bool = False
    # The backing chat's muted_until (only set when actually muted) — lets the
    # conversation header render the "Unmute notifications · Muted until …" row.
    muted_until: Optional[datetime] = None
    member_count: int = 0
    # Preview/time mirror a chat's last message (only set for member groups).
    last_message_preview: Optional[str] = None
    last_message_sender_prefix: Optional[str] = None
    last_activity_at: Optional[datetime] = None
    unread_count: int = 0
    # Set when the group opens as a real conversation.
    chat_id: Optional[str] = None
    # Drives the group-info "Group created by … on … at …" footer.
    created_by_name: Optional[str] = None
    created_at: Optional[datetime] = None
    # A few member avatar URLs for the "Join group" modal's overflow cluster
    # (preview only — the "+N" count comes from member_count). Empty for groups
    # the user is already in / the announcement.
    member_avatars: list[str] = []


class CommunitySchema(_Base):
    """A WhatsApp Community with its groups pre-split into the three buckets the
    UI renders: the pinned announcement group, "Groups you're in", and
    "Groups you can join"."""

    id: str
    name: str
    profile_picture_url: Optional[str] = None
    avatar_initials: Optional[str] = None
    description: Optional[str] = None
    announcement: Optional[CommunityGroupSchema] = None
    member_groups: list[CommunityGroupSchema] = []
    joinable_groups: list[CommunityGroupSchema] = []
    # Groups the signed-in user proposed, awaiting admin approval.
    suggested_groups: list[CommunityGroupSchema] = []


class CommunityAdminSchema(_Base):
    """A community admin row in the "Message community admin" sheet."""

    id: str
    name: Optional[str] = None
    phone_e164: Optional[str] = None
    about: Optional[str] = None
    profile_picture_url: Optional[str] = None
    avatar_initials: Optional[str] = None
    # Resolved from the admin's phone → Contact.jid so the sheet can open a 1:1
    # chat on click. Null when the admin isn't a saved contact.
    jid: Optional[str] = None


class CommunityMemberSchema(_Base):
    """A member row in the Community-info "Community members" list."""

    id: str
    name: Optional[str] = None
    about: Optional[str] = None
    profile_picture_url: Optional[str] = None
    avatar_initials: Optional[str] = None
    role: str = "member"
    is_self: bool = False


class CommunityDetailSchema(_Base):
    """Full community info shown in the Community-info drawer."""

    id: str
    name: str
    profile_picture_url: Optional[str] = None
    avatar_initials: Optional[str] = None
    description: Optional[str] = None
    group_count: int = 0
    created_by_name: Optional[str] = None
    created_at: Optional[datetime] = None
    # Backing chat of the Announcements group — powers the Announcements tab.
    announcement_chat_id: Optional[str] = None
    members: list[CommunityMemberSchema] = []


# ─── Message ─────────────────────────────────────────────────────────────────


class ReactionSchema(_Base):
    reactor_jid: str
    emoji: str


class MediaSchema(_Base):
    media_type: str
    url: str
    mimetype: Optional[str] = None
    file_name: Optional[str] = None
    file_length: Optional[int] = None
    page_count: Optional[int] = None
    caption: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    seconds: Optional[int] = None
    # Server-rendered first-page thumb (PDFs only). Set when the upload
    # handler successfully calls pypdfium2 → PNG; null otherwise. Frontend
    # bubble uses this to paint a real preview instead of the white box.
    preview_url: Optional[str] = None
    # "View once" — recipient may open the media a single time. Surfaced from
    # message_media.view_once. Photo/video bubbles render as a compact lock-
    # and-label pill when this is true.
    view_once: bool = False


class InteractiveSchema(_Base):
    kind: str
    header_text: Optional[str] = None
    body_text: str
    footer_text: Optional[str] = None
    list_button_text: Optional[str] = None
    sections: Optional[list[dict[str, Any]]] = None
    buttons: Optional[list[dict[str, Any]]] = None


class ChannelPostSchema(_Base):
    view_count: int
    reaction_counts: dict[str, int] = {}
    forward_count: int = 0


class PollVoterSchema(_Base):
    """A single voter row, rich enough for the "View votes" drawer."""

    jid: str
    display_name: str
    profile_picture_url: Optional[str] = None
    phone_e164: Optional[str] = None
    voted_at: datetime


class PollOptionSchema(_Base):
    """One option as serialised onto a poll message."""

    id: str
    idx: int
    text: str
    vote_count: int = 0
    # JIDs that voted for this option — lets the client highlight the
    # current viewer's selections without an extra round-trip.
    voter_jids: list[str] = []
    # Full voter details (name, avatar, phone, voted_at). Empty when no votes.
    # Used by the View-votes drawer; the optimistic toggle logic continues
    # to read voter_jids so it stays cheap to update locally.
    voters: list[PollVoterSchema] = []


class PollSchema(_Base):
    """The full poll payload attached to a message of type "poll"."""

    question: str
    allow_multiple: bool
    options: list[PollOptionSchema] = []


class EventSchema(_Base):
    """The full event payload attached to a message of type "event"."""

    name: str
    description: Optional[str] = None
    starts_at: datetime
    ends_at: Optional[datetime] = None
    location: Optional[str] = None
    call_link: bool = False
    # "voice" or "video" — only meaningful when call_link=True.
    call_type: Optional[str] = None
    require_approval: bool = False
    # Cancelled events keep their data but render greyed with an "Event
    # cancelled" rail in place of "Edit event".
    is_cancelled: bool = False
    # ISO timestamp of the last edit (mirrors message.edited_at). Lets the
    # client render "Edited 6:30 pm" in place of the bare time.
    edited_at: Optional[datetime] = None
    # RSVP not modelled yet — the sender is always counted as "going".
    going_count: int = 1
    going_jids: list[str] = []


class ContactCardSchema(_Base):
    """The contact-card payload attached to a message of type "contact".

    Stores a snapshot of the shared contact's display info at send time so the
    bubble keeps rendering even if the original contact is later renamed or
    deleted from the sender's address book."""

    contact_jid: Optional[str] = None
    display_name: str
    phone_e164: Optional[str] = None
    profile_picture_url: Optional[str] = None


class CartItemSchema(_Base):
    """One snapshotted line item inside a "cart sent" message."""

    product_id: str
    name: str
    price: int
    sale_price: Optional[int] = None
    currency: str
    image_url: Optional[str] = None
    quantity: int


class CartRefSchema(_Base):
    """Inline shopping-cart snapshot for "cart" message bubbles.

    The bubble renders item_count + total + a per-item line; values are
    snapshotted at send time so later catalogue edits don't change the
    historical bubble.
    """

    item_count: int
    total_amount: int
    currency: str
    items: list[CartItemSchema] = []


class ProductRefSchema(_Base):
    """Inline catalogue-item snapshot for "product" message bubbles.

    Joins through ``MessageProduct`` to ``Product`` and renders just the
    fields the chat bubble needs (name + first image + currency-aware
    price). Re-reads ``Product`` so price/visibility edits reflect live.
    """

    id: str
    name: str
    description: Optional[str] = None
    price: int
    sale_price: Optional[int] = None
    currency: str
    image_url: Optional[str] = None


class ReplyInlineSchema(_Base):
    """Denormalised snapshot of a referenced reply target — surfaced inline so
    a quoted-reply bubble can render the preview even when the original lives
    in a different chat (e.g. "Reply privately" from a group → 1:1)."""

    author_name: str
    text: str
    kind: Literal["text", "image", "document", "video", "cart"]
    thumbnail_url: Optional[str] = None
    # Source chat the referenced message lives in — drives the cross-chat
    # quote-tap navigation (open the source chat + flash the message).
    chat_id: str


class ForwardedFromSchema(_Base):
    """Origin channel of a channel→channel forward — drives the target feed's
    "Forwarded · {name}" header + "View channel" CTA back to the source."""

    chat_id: str
    name: str


class StatusReplySchema(_Base):
    """Snapshot of the status (story) a message is replying to — drives the
    "{author} · Status" quote rendered above the reply text in the bubble."""

    author_name: str
    # "text" surfaces the status text; "image"/"video" show a "Photo"/"Video"
    # label with the thumbnail tile on the right of the quote.
    kind: Literal["text", "image", "video"]
    text: str
    thumbnail_url: Optional[str] = None


class MessageSchema(_Base):
    id: str
    chat_id: str
    sender_jid: Optional[str] = None
    # Display name resolved from the sender's contact (groups only).
    sender_display_name: Optional[str] = None
    from_me: bool
    timestamp: datetime
    type: str
    status: int
    # Receipt times (own messages only): shown as "Delivered" / "Read" in Message info.
    delivered_at: Optional[datetime] = None
    read_at: Optional[datetime] = None
    text: Optional[str] = None
    media: Optional[MediaSchema] = None
    interactive: Optional[InteractiveSchema] = None
    channel_post: Optional[ChannelPostSchema] = None
    poll: Optional[PollSchema] = None
    event: Optional[EventSchema] = None
    # List rather than singleton so a single share-action carries N contacts.
    # An empty list means this isn't a "contact" message.
    contacts: list[ContactCardSchema] = []
    # Single attached catalogue item — non-null when type == "product".
    product: Optional[ProductRefSchema] = None
    # Snapshotted cart — non-null when type == "cart".
    cart: Optional[CartRefSchema] = None
    reactions: list[ReactionSchema] = []
    mentions: Optional[list[str]] = None
    reply_to_message_id: Optional[str] = None
    # Inline preview of the referenced reply target — populated by
    # list_messages only when the referenced message lives in a DIFFERENT
    # chat (cross-chat "Reply privately"). Same-chat replies leave this null
    # because the frontend can already resolve the target from `arr`.
    reply_to_inline: Optional[ReplyInlineSchema] = None
    # Snapshot of the quoted status when this message is a reply-to-status.
    status_reply: Optional[StatusReplySchema] = None
    is_forwarded: bool = False
    # Sender dismissed the composer's link preview — render no preview card.
    link_preview_disabled: bool = False
    # Origin channel for a channel→channel forward (else null).
    forwarded_from: Optional[ForwardedFromSchema] = None
    edited_at: Optional[datetime] = None
    deleted_for_everyone: bool = False
    # Pin metadata — both NULL when the message isn't pinned. The frontend
    # cycles through every pinned row in pinned_at-ascending order.
    pinned_at: Optional[datetime] = None
    pin_expires_at: Optional[datetime] = None
    # When the user starred this message; NULL = not starred.
    starred_at: Optional[datetime] = None
    # True when this message was delivered as part of a broadcast campaign —
    # drives the small broadcast glyph the bubble meta row renders left of
    # the time on the recipient side.
    broadcast: bool = False


class StarredMessageSchema(MessageSchema):
    """A starred message plus the metadata the Starred-messages sidebar
    needs to render its "{sender} ▸ {chat_title}" header without an extra
    lookup roundtrip per row."""

    chat_title: str
    chat_type: Literal[
        "individual", "group", "channel", "community", "broadcast", "status"
    ]
    chat_profile_picture_url: Optional[str] = None
    # Display name of the sender (resolved from contacts / users), useful
    # when the row isn't from-me. For from-me rows the client renders "You".
    sender_display_name_resolved: Optional[str] = None


# ─── Status (stories) ────────────────────────────────────────────────────────


class StatusItemSchema(_Base):
    """A single status update (one story slide)."""

    id: str
    type: Literal["text", "image", "video"]
    text_content: Optional[str] = None
    media_url: Optional[str] = None
    media_mimetype: Optional[str] = None
    media_duration_seconds: Optional[int] = None
    thumbnail_url: Optional[str] = None
    background_color: Optional[str] = None
    font: Optional[str] = None
    caption: Optional[str] = None
    created_at: datetime
    expires_at: datetime
    is_viewed: bool = False


class StatusAuthorSchema(_Base):
    """A contact who has one or more active status updates."""

    user_id: str
    jid: str
    name: str
    profile_picture_url: Optional[str] = None
    avatar_initials: str
    is_muted: bool = False
    total_count: int = 0
    unviewed_count: int = 0
    is_viewed: bool = False
    latest_status_at: datetime
    statuses: list[StatusItemSchema] = []


class MyStatusSchema(_Base):
    """The signed-in owner's own status summary."""

    user_id: str
    profile_picture_url: Optional[str] = None
    avatar_initials: str
    has_status: bool = False
    total_count: int = 0
    # Mirror StatusAuthorSchema: how many of my own updates I haven't opened yet,
    # and whether the ring should render in the grey "viewed" state.
    unviewed_count: int = 0
    is_viewed: bool = False
    latest_status_at: Optional[datetime] = None
    statuses: list[StatusItemSchema] = []


class StatusFeedSchema(_Base):
    """Grouped status feed mirroring the WhatsApp Status panel sections."""

    my_status: MyStatusSchema
    recent: list[StatusAuthorSchema] = []
    viewed: list[StatusAuthorSchema] = []
    hidden: list[StatusAuthorSchema] = []


# ─── Status privacy ──────────────────────────────────────────────────────────

StatusPrivacyMode = Literal["my_contacts", "my_contacts_except", "only_share_with"]


class StatusPrivacySchema(_Base):
    """Who can see the owner's status updates (WhatsApp "Status privacy")."""

    mode: StatusPrivacyMode = "my_contacts"
    excluded_contact_ids: list[str] = []
    included_contact_ids: list[str] = []


class StatusPrivacyUpdate(BaseModel):
    """Request body for replacing the status-privacy configuration."""

    mode: StatusPrivacyMode
    excluded_contact_ids: list[str] = []
    included_contact_ids: list[str] = []


class StatusMuteRequest(BaseModel):
    """Hide/unhide a status author's updates (moves them to/from Hidden)."""

    user_id: str
    muted: bool = True


# ─── Privacy settings (Settings → Privacy) ───────────────────────────────────

AudienceMode = Literal["everyone", "contacts", "contacts_except", "nobody"]
OnlineMode = Literal["everyone", "same_as_last_seen"]
GroupsMode = Literal["everyone", "contacts", "contacts_except"]
MessageTimerMode = Literal["off", "24h", "7d", "90d"]


class PrivacySettingsSchema(_Base):
    """The full Settings → Privacy object for the signed-in user.

    Status-privacy ("only share with…") and the blocked-contacts list are
    surfaced through their own endpoints (``/status/privacy`` and
    ``/contacts/blocked``); everything else on the Privacy screen lives here.
    """

    last_seen: AudienceMode = "everyone"
    last_seen_excluded: list[str] = []
    online: OnlineMode = "everyone"
    profile_photo: AudienceMode = "everyone"
    profile_photo_excluded: list[str] = []
    about: AudienceMode = "everyone"
    about_excluded: list[str] = []
    read_receipts: bool = True
    default_message_timer: MessageTimerMode = "off"
    groups: GroupsMode = "everyone"
    groups_excluded: list[str] = []
    app_lock_enabled: bool = False
    block_unknown_messages: bool = False
    disable_link_previews: bool = False


class PrivacySettingsUpdate(BaseModel):
    """Partial update — selections save immediately, one (or few) fields at a time."""

    model_config = ConfigDict(extra="forbid")

    last_seen: Optional[AudienceMode] = None
    last_seen_excluded: Optional[list[str]] = None
    online: Optional[OnlineMode] = None
    profile_photo: Optional[AudienceMode] = None
    profile_photo_excluded: Optional[list[str]] = None
    about: Optional[AudienceMode] = None
    about_excluded: Optional[list[str]] = None
    read_receipts: Optional[bool] = None
    default_message_timer: Optional[MessageTimerMode] = None
    groups: Optional[GroupsMode] = None
    groups_excluded: Optional[list[str]] = None
    app_lock_enabled: Optional[bool] = None
    block_unknown_messages: Optional[bool] = None
    disable_link_previews: Optional[bool] = None


# ─── Notification settings (Settings → Notifications) ─────────────────────────


class NotificationSettingsSchema(_Base):
    """The full Settings → Notifications object for the signed-in user.

    Three per-category groups (messages / groups / status), each with a
    show-notifications, show-reaction-notifications and play-sound toggle, plus
    three global toggles. Defaults mirror WhatsApp Web.
    """

    messages_show: bool = False
    messages_reactions: bool = False
    messages_sound: bool = True
    groups_show: bool = False
    groups_reactions: bool = False
    groups_sound: bool = True
    status_show: bool = False
    status_reactions: bool = False
    status_sound: bool = True
    show_previews: bool = True
    outgoing_sounds: bool = False
    background_sync: bool = False


class NotificationSettingsUpdate(BaseModel):
    """Partial update — toggles save immediately, one (or few) fields at a time."""

    model_config = ConfigDict(extra="forbid")

    messages_show: Optional[bool] = None
    messages_reactions: Optional[bool] = None
    messages_sound: Optional[bool] = None
    groups_show: Optional[bool] = None
    groups_reactions: Optional[bool] = None
    groups_sound: Optional[bool] = None
    status_show: Optional[bool] = None
    status_reactions: Optional[bool] = None
    status_sound: Optional[bool] = None
    show_previews: Optional[bool] = None
    outgoing_sounds: Optional[bool] = None
    background_sync: Optional[bool] = None


# ─── Chat settings (Settings → Chats) ─────────────────────────────────────────

ThemeMode = Literal["light", "dark", "system"]
MediaUploadQuality = Literal["standard", "hd"]

# A chat wallpaper is a hex colour (#RGB or #RRGGBB) or None for the default.
_HEX_COLOUR_RE = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})")


class ChatSettingsSchema(_Base):
    """The full Settings → Chats object for the signed-in user.

    Covers Display (theme, wallpaper + doodles) and Chat settings (media upload
    quality, media auto-download, and the inline spell-check / emoji-replace /
    enter-is-send toggles). ``wallpaper`` maps to ``UserPreferences.wallpaper_url``.
    """

    theme: ThemeMode = "dark"
    wallpaper: Optional[str] = None
    wallpaper_doodles: bool = True
    media_upload_quality: MediaUploadQuality = "standard"
    media_autodownload_photos: bool = True
    media_autodownload_audio: bool = True
    media_autodownload_videos: bool = False
    media_autodownload_documents: bool = False
    spell_check: bool = True
    replace_text_with_emoji: bool = True
    enter_to_send: bool = True


class ChatSettingsUpdate(BaseModel):
    """Partial update — every control saves immediately, no Save button."""

    model_config = ConfigDict(extra="forbid")

    theme: Optional[ThemeMode] = None
    wallpaper: Optional[str] = None
    wallpaper_doodles: Optional[bool] = None
    media_upload_quality: Optional[MediaUploadQuality] = None
    media_autodownload_photos: Optional[bool] = None
    media_autodownload_audio: Optional[bool] = None
    media_autodownload_videos: Optional[bool] = None
    media_autodownload_documents: Optional[bool] = None
    spell_check: Optional[bool] = None
    replace_text_with_emoji: Optional[bool] = None
    enter_to_send: Optional[bool] = None

    @field_validator("wallpaper")
    @classmethod
    def _validate_wallpaper(cls, value: Optional[str]) -> Optional[str]:
        # Empty string is the "restore default" sentinel from the picker.
        if value is None or value == "":
            return None
        if not _HEX_COLOUR_RE.fullmatch(value):
            raise ValueError("wallpaper must be a hex colour like #0F2424")
        return value


class StatusCreate(BaseModel):
    """Request body for publishing a new status (text / image / video).

    For image/video, ``media_data`` is the media as a base64 data URL
    (``data:<mime>;base64,...``) or raw base64; the server decodes it and stores
    the bytes, returning a stable ``media_url``. (``create_status`` enforces that
    ``media_data`` is present for image/video.)
    """

    model_config = ConfigDict(extra="forbid")

    type: Literal["text", "image", "video"]
    text_content: Optional[str] = None
    background_color: Optional[str] = None
    font: Optional[str] = None
    caption: Optional[str] = None
    media_data: Optional[str] = None
    media_mimetype: Optional[str] = None
    media_duration_seconds: Optional[int] = Field(default=None, ge=0)


class StatusViewerSchema(_Base):
    """One viewer of the owner's status (powers the "Viewed by" sheet)."""

    user_id: str
    name: str
    profile_picture_url: Optional[str] = None
    avatar_initials: str
    viewed_at: datetime


class StatusViewsSchema(_Base):
    """Who has viewed a given status of the owner's, most-recent first."""

    count: int = 0
    viewers: list[StatusViewerSchema] = []


# ─── Quick reply / Auto reply / Label ────────────────────────────────────────


class QuickReplySchema(_Base):
    """A saved quick reply — a keyboard shortcut for a frequently sent message.
    In a chat the owner types ``/<shortcut>`` to insert ``message_text``."""

    id: str = Field(description="Stable id.", examples=["qr_demo"])
    shortcut: str = Field(
        description='The shortcut keyword (typed after "/" in a chat).',
        examples=["pricing"],
    )
    message_text: str = Field(
        description="The message inserted when the shortcut is used.",
        examples=["Three tiers — Starter, Growth, Enterprise. Full breakdown: …"],
    )
    media_attachment_url: Optional[str] = Field(
        default=None, description="Optional attached image/media URL.", examples=[None]
    )
    keyword_tags: list[str] = Field(
        default=[],
        description="Optional keywords that also surface this reply.",
        examples=[["pricing", "cost", "plans"]],
    )
    created_at: datetime = Field(description="When the quick reply was created (UTC).")


class QuickReplyCreate(BaseModel):
    """POST body for adding a quick reply. Mirrors the web "Add quick reply"
    modal (shortcut + reply message); ``shortcut`` is unique per business."""

    shortcut: str = Field(
        min_length=1,
        max_length=25,
        description='Shortcut keyword, max 25 chars. Stored without the leading "/".',
        examples=["pricing"],
    )
    message_text: str = Field(
        min_length=1,
        max_length=500,
        description="The reply message to insert (required).",
        examples=["Three tiers — Starter, Growth, Enterprise."],
    )
    media_attachment_url: Optional[str] = Field(
        default=None, max_length=2048, description="Optional attached media URL."
    )
    keyword_tags: list[str] = Field(
        default_factory=list, description="Optional keywords for discovery."
    )


class QuickReplyUpdate(BaseModel):
    """PATCH body for editing a quick reply. Every field optional; only what's
    sent is applied."""

    model_config = ConfigDict(extra="forbid")

    shortcut: Optional[str] = Field(
        default=None, min_length=1, max_length=25, description="New shortcut keyword."
    )
    message_text: Optional[str] = Field(
        default=None, min_length=1, max_length=500, description="New reply message."
    )
    media_attachment_url: Optional[str] = Field(
        default=None, max_length=2048, description="New attached media URL (or null to clear)."
    )
    keyword_tags: Optional[list[str]] = Field(
        default=None, description="Replace the keyword list."
    )


class AutoReplySchema(_Base):
    id: str
    type: str
    is_enabled: bool
    message_text: str
    schedule: str
    recipients: str


class ProductSchema(_Base):
    """A catalogue item. Prices are integers in the smallest currency unit
    (paise for INR, cents for USD)."""

    id: str
    retailer_id: str
    name: str
    description: Optional[str] = None
    price: int
    sale_price: Optional[int] = None
    currency: str
    image_urls: list[str] = []
    availability: str
    condition: str
    visibility: str
    category: Optional[str] = None
    brand: Optional[str] = None
    link: Optional[str] = None
    country_of_origin: Optional[str] = None
    importer_not_applicable: bool = False
    importer_name: Optional[str] = None
    importer_address_line1: Optional[str] = None
    importer_address_line2: Optional[str] = None
    importer_city: Optional[str] = None
    importer_region: Optional[str] = None
    importer_country: Optional[str] = None
    importer_zip: Optional[str] = None
    is_hidden: bool
    created_at: datetime


class ProductCreate(BaseModel):
    """POST body for adding a catalogue item. Mirrors the add-item form."""

    name: str = Field(
        min_length=1,
        max_length=200,
        description="Product name (required).",
        examples=["Handwoven Cotton Scarf"],
    )
    price: int = Field(
        default=0,
        ge=0,
        description=(
            "Price in the smallest currency unit (paise/cents). Optional — the "
            'add-item form labels it "Recommended"; 0 means no price set.'
        ),
        examples=[49900],
    )
    image_urls: list[str] = Field(
        min_length=1,
        description="At least one image (base64 data URL or path). Required to publish.",
        examples=[["data:image/jpeg;base64,/9j/4AAQ..."]],
    )
    currency: str = Field(
        default="INR",
        min_length=3,
        max_length=3,
        description="ISO-4217 currency code; defaults to INR (₹).",
        examples=["INR"],
    )
    retailer_id: Optional[str] = Field(
        default=None,
        max_length=100,
        description="Item code, unique per business. Auto-generated when omitted.",
        examples=["SCARF-001"],
    )
    sale_price: Optional[int] = Field(
        default=None, ge=0, description="Optional discounted price (minor units).", examples=[39900]
    )
    description: Optional[str] = Field(
        default=None, description="Optional item description.", examples=["100% cotton, 2m long."]
    )
    link: Optional[str] = Field(
        default=None, max_length=2000, description="Optional product URL.", examples=["shop.example/scarf"]
    )
    category: Optional[str] = Field(default=None, max_length=200, description="Optional category.")
    brand: Optional[str] = Field(default=None, max_length=120, description="Optional brand.")
    country_of_origin: str = Field(
        ...,
        min_length=1,
        max_length=80,
        description="Country of origin (picker). Required — every item must declare one.",
        examples=["India"],
    )
    # Importer information — surfaced on the form when the country of origin is
    # foreign (Indian law). All optional.
    importer_not_applicable: bool = Field(
        default=False, description="Item is a service / non-physical good (no importer info)."
    )
    importer_name: Optional[str] = Field(default=None, max_length=200, description="Importer name.")
    importer_address_line1: Optional[str] = Field(default=None, max_length=300, description="Importer address line 1.")
    importer_address_line2: Optional[str] = Field(default=None, max_length=300, description="Importer address line 2.")
    importer_city: Optional[str] = Field(default=None, max_length=120, description="Importer city.")
    importer_region: Optional[str] = Field(default=None, max_length=120, description="Importer region.")
    importer_country: Optional[str] = Field(default=None, max_length=80, description="Importer country.")
    importer_zip: Optional[str] = Field(default=None, max_length=20, description="Importer ZIP/postal code.")
    is_hidden: bool = Field(
        default=False, description="Hide the item from the public catalogue.", examples=[False]
    )


class ProductUpdate(BaseModel):
    """PATCH body for editing a catalogue item. Fields are optional EXCEPT
    ``country_of_origin``, which is required on every edit (policy: an item may
    never be left without a country of origin)."""

    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=1, max_length=200, description="Product name.")
    price: Optional[int] = Field(default=None, ge=0, description="Price in minor units.")
    image_urls: Optional[list[str]] = Field(
        default=None, min_length=1, description="At least one image when provided."
    )
    currency: Optional[str] = Field(default=None, min_length=3, max_length=3, description="ISO-4217 code.")
    retailer_id: Optional[str] = Field(default=None, max_length=100, description="Item code (unique per business).")
    sale_price: Optional[int] = Field(default=None, ge=0, description="Discounted price (minor units).")
    description: Optional[str] = Field(default=None, description="Item description.")
    link: Optional[str] = Field(default=None, max_length=2000, description="Product URL.")
    category: Optional[str] = Field(default=None, max_length=200, description="Category.")
    brand: Optional[str] = Field(default=None, max_length=120, description="Brand.")
    country_of_origin: str = Field(
        ...,
        min_length=1,
        max_length=80,
        description="Country of origin. Required on update — an item may never be left without one.",
        examples=["India"],
    )
    importer_not_applicable: Optional[bool] = Field(default=None, description="Item is a service / non-physical good.")
    importer_name: Optional[str] = Field(default=None, max_length=200, description="Importer name.")
    importer_address_line1: Optional[str] = Field(default=None, max_length=300, description="Importer address line 1.")
    importer_address_line2: Optional[str] = Field(default=None, max_length=300, description="Importer address line 2.")
    importer_city: Optional[str] = Field(default=None, max_length=120, description="Importer city.")
    importer_region: Optional[str] = Field(default=None, max_length=120, description="Importer region.")
    importer_country: Optional[str] = Field(default=None, max_length=80, description="Importer country.")
    importer_zip: Optional[str] = Field(default=None, max_length=20, description="Importer ZIP/postal code.")
    is_hidden: Optional[bool] = Field(default=None, description="Hide/show the item.")


# ─── Collection ──────────────────────────────────────────────────────────────


class CollectionSchema(_Base):
    """A catalogue collection — a named group of products (many-to-many)."""

    id: str
    name: str
    status: str
    product_ids: list[str] = []


class CollectionCreate(BaseModel):
    """POST body for a new collection. Mirrors the 'New collection' screen
    (name capped at 30 chars + an optional initial set of items)."""

    name: str = Field(
        min_length=1,
        max_length=30,
        description="Collection name (max 30 characters).",
        examples=["Summer Picks"],
    )
    product_ids: list[str] = Field(
        default=[],
        description="IDs of products to place in the collection.",
        examples=[["p_starter", "p_growth"]],
    )


class CollectionUpdate(BaseModel):
    """PATCH body for a collection — rename and/or replace its item set."""

    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(
        default=None, min_length=1, max_length=30, description="New collection name."
    )
    product_ids: Optional[list[str]] = Field(
        default=None,
        description="Full replacement set of product IDs in the collection.",
    )


# ─── Business broadcast: audiences (broadcast lists) + campaigns ──────────────


class BroadcastButtonSchema(BaseModel):
    """Optional call-to-action button attached to a broadcast message."""

    type: Literal["custom_reply", "phone_call", "website"] = Field(
        description="Button kind: a 1-tap quick reply, a WhatsApp call, or a website link.",
        examples=["website"],
    )
    text: str = Field(min_length=1, max_length=25, description="Button label.", examples=["Shop now"])
    value: Optional[str] = Field(
        default=None,
        max_length=2048,
        description="Target — a URL (website) or phone number (phone_call); null for custom_reply.",
        examples=["+1 415 555 0100"],
    )


class BroadcastAudienceSchema(_Base):
    """A broadcast audience — a named list of recipient chats ("Audiences" tab)."""

    id: str = Field(description="Stable id.", examples=["bl_renewals_jul"])
    name: str = Field(description="Audience name.", examples=["July Renewals"])
    recipient_count: int = Field(description="Number of recipient chats.", examples=[3])
    last_broadcast_at: Optional[datetime] = Field(
        default=None, description="When this audience was last broadcast to (UTC); null if never."
    )
    created_at: datetime = Field(description="When the audience was created (UTC).")
    muted_until: Optional[datetime] = Field(
        default=None,
        description="When the audience's mute expires (UTC); null = not muted. Far-future = indefinite.",
    )
    archived: bool = Field(
        default=False,
        description="True when the audience row should appear under the chats-sidebar Archived section.",
    )
    label_ids: list[str] = Field(
        default_factory=list,
        description="IDs of the labels this audience is tagged with — mirrors `chat.label_ids`.",
    )


class BroadcastAudienceDetailSchema(BroadcastAudienceSchema):
    """An audience plus its member chat IDs (used to pre-fill the edit picker)."""

    recipient_chat_ids: list[str] = Field(
        default=[], description="Chat IDs of the recipients.", examples=[["chat_anjali"]]
    )


class BroadcastAudienceCreate(BaseModel):
    """POST body for a new broadcast audience."""

    name: Optional[str] = Field(
        default=None, max_length=100, description="Audience name; auto-derived when blank."
    )
    recipient_chat_ids: list[str] = Field(
        min_length=1, description="Chat IDs to include (at least one).", examples=[["chat_anjali"]]
    )


class BroadcastAudienceUpdate(BaseModel):
    """PATCH body — rename and/or replace the recipient set."""

    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=1, max_length=100, description="New name.")
    recipient_chat_ids: Optional[list[str]] = Field(
        default=None, min_length=1, description="Full replacement set of recipient chat IDs."
    )


class BroadcastSchema(_Base):
    """A sent broadcast campaign (the "Broadcasts" tab)."""

    id: str = Field(description="Stable id.", examples=["bc_ab12cd34"])
    audience_name: str = Field(description="Audience name at send time.", examples=["July Renewals"])
    name: Optional[str] = Field(
        default=None,
        description="User-set display title shown in place of \"Created on …\" "
        "in the broadcast-details hero. Null = use the default label.",
        examples=["Renewal blast — July"],
    )
    message_text: str = Field(description="The broadcast message.", examples=["Our July offer is live!"])
    button: Optional[BroadcastButtonSchema] = Field(default=None, description="Optional CTA button.")
    attachment_url: Optional[str] = Field(
        default=None,
        description="Optional image/data URL attachment that was sent with the broadcast.",
    )
    attachment_kind: Optional[str] = Field(
        default=None,
        description="\"image\" | \"document\" — drives how the audience-feed bubble renders.",
    )
    attachment_name: Optional[str] = Field(
        default=None,
        description="File name when the attachment is a document.",
    )
    attachment_preview_url: Optional[str] = Field(
        default=None,
        description="First-page PNG preview for document attachments (PDFs only). Server-derived from the stored upload.",
    )
    attachment_page_count: Optional[int] = Field(
        default=None,
        description="Page count for document attachments (PDFs only).",
    )
    attachment_size: Optional[int] = Field(
        default=None,
        description="Byte length of the stored document attachment.",
    )
    attachment_ext: Optional[str] = Field(
        default=None,
        description="Uppercase 3-letter extension of the stored document (e.g. PDF, DOC).",
    )
    broadcast_list_id: Optional[str] = Field(
        default=None,
        description="Source audience id (null when the audience was deleted).",
    )
    starred_at: Optional[datetime] = Field(
        default=None,
        description="Set when the user has starred this broadcast (drives the bubble star + Starred-sidebar inclusion).",
    )
    reply_to_broadcast_id: Optional[str] = Field(
        default=None,
        description="When set, this broadcast is a quote-reply to another broadcast — fired by clicking that broadcast's CTA in the audience-conv view.",
    )
    reply_to_text: Optional[str] = Field(
        default=None,
        description="Snippet of the quoted broadcast's message text (rendered in the quote bar). Null when reply_to_broadcast_id is null or the source row was deleted.",
    )
    recipient_count: int = Field(description="How many recipients received it.", examples=[3])
    estimated_cost: int = Field(
        description="Estimated cost in minor units (paise) — billing is simulated.", examples=[264]
    )
    sent_at: datetime = Field(description="When the broadcast was sent (UTC).")


class BroadcastDetailSchema(BroadcastSchema):
    """Detailed view of a sent broadcast — adds the audience id + recipient chat
    IDs so the right-side "Broadcast details" drawer can render the recipient
    list. Recipients are best-effort: derived from the source audience's current
    members at view time (empty when the audience has since been deleted)."""

    broadcast_list_id: Optional[str] = Field(
        default=None, description="Source audience id (null when the audience was deleted)."
    )
    recipient_chat_ids: list[str] = Field(
        default_factory=list,
        description="Chat ids of the broadcast's recipients (resolved at view time).",
    )
    # Performance section state — once the user hits Refresh in the drawer, this
    # flag flips true (server-side) and the metric rows stay expanded across
    # reloads. Values are stubbed for now (real read/reply analytics are out
    # of scope for the demo); Delivered = recipient_count.
    metrics_synced: bool = Field(
        default=False,
        description="True once Refresh has been pressed; drives the expanded metric rows.",
    )
    metrics_synced_at: Optional[datetime] = Field(
        default=None,
        description="Server clock of the last Refresh press; null before first refresh.",
    )
    delivered_count: int = Field(
        default=0,
        description="Number of recipients the broadcast was delivered to.",
    )
    read_rate: Optional[float] = Field(
        default=None,
        description="Read rate as 0..1 — null when analytics are unavailable (always null in this clone).",
    )
    reply_rate: Optional[float] = Field(
        default=None,
        description="Reply rate as 0..1 — null when analytics are unavailable (always null in this clone).",
    )


class BroadcastCreate(BaseModel):
    """POST body for sending a broadcast (the "Create broadcast" composer)."""

    audience_id: str = Field(description="Audience to broadcast to.", examples=["bl_renewals_jul"])
    text: str = Field(
        min_length=1, max_length=8000, description="The message sent to every recipient."
    )
    button: Optional[BroadcastButtonSchema] = Field(default=None, description="Optional CTA button.")
    attachment_url: Optional[str] = Field(
        default=None,
        max_length=30_000_000,
        description="Optional image or document (base64 data URL or path).",
    )
    attachment_kind: Optional[str] = Field(
        default=None,
        description="\"image\" | \"document\" — chooses how the per-recipient bubble renders.",
    )
    attachment_name: Optional[str] = Field(
        default=None,
        max_length=255,
        description="File name (only used for documents).",
    )
    reply_to_broadcast_id: Optional[str] = Field(
        default=None,
        description="When set, this broadcast is a quote-reply to the referenced broadcast — fired by clicking that broadcast's `custom_reply` CTA in the audience-conv view.",
    )


# ─── Disappearing messages: "Apply this message timer to existing chats" ────


class EphemeralCandidate(_Base):
    """One row of the "Select chats" picker (web.whatsapp.com dm-chat-picker):
    every individual/group chat incl. archived and community member groups,
    excluding announcement groups, channels and broadcast lists."""

    id: str
    jid: Optional[str] = None
    type: Literal["individual", "group"]
    title: str
    profile_picture_url: Optional[str] = None
    avatar_initials: str
    is_self: bool = False
    # Blue "official account" badge drawn after the title.
    is_verified: bool = False
    # "Message yourself" / contact about text / member names, or the
    # "You can't edit group settings" notice when the row is locked.
    subtitle: str = ""
    # False for groups where only admins may edit settings and we're a member.
    can_edit: bool = True
    # Current per-chat timer in seconds (0 = off) — pre-checks the row.
    ephemeral_duration: int = 0
    last_activity_at: Optional[datetime] = None


class EphemeralApplyRequest(BaseModel):
    chat_ids: list[str] = Field(min_length=1, max_length=2000)
    ephemeral_duration: int = Field(ge=0)


class EphemeralApplyResult(_Base):
    """Chats whose timer actually changed (each got a system pill)."""

    updated_chat_ids: list[str]
