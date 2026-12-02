"""User, business profile, and user preferences models.

The ``users`` table holds the signed-in WhatsApp Business owner (id from
``settings.current_user_id``). ``business_profiles`` extends it with the WA
Business-specific fields (vertical, hours, address) and ``user_preferences``
holds the Settings panel state.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    jid: Mapped[str] = mapped_column(String(80), nullable=False, unique=True, index=True)
    phone_e164: Mapped[Optional[str]] = mapped_column(String(20), unique=True, index=True)
    push_name: Mapped[Optional[str]] = mapped_column(String(80))
    about: Mapped[Optional[str]] = mapped_column(String(139))
    profile_picture_url: Mapped[Optional[str]] = mapped_column(String(512))
    is_business: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verified_name: Mapped[Optional[str]] = mapped_column(String(80))
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    business_profile: Mapped[Optional["BusinessProfile"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    preferences: Mapped[Optional["UserPreferences"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class BusinessProfile(Base):
    __tablename__ = "business_profiles"

    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    vertical: Mapped[str] = mapped_column(String(40), default="UNDEFINED", nullable=False)
    # Up to 3 business categories shown on the profile (the "Business categories"
    # picker). `vertical` stays the single primary category for API compatibility;
    # `categories[0]` mirrors it when set.
    categories: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(512))
    email: Mapped[Optional[str]] = mapped_column(String(128))
    websites: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    street: Mapped[Optional[str]] = mapped_column(String(256))
    city: Mapped[Optional[str]] = mapped_column(String(80))
    state: Mapped[Optional[str]] = mapped_column(String(80))
    postal_code: Mapped[Optional[str]] = mapped_column(String(20))
    country: Mapped[Optional[str]] = mapped_column(String(80))
    latitude: Mapped[Optional[float]] = mapped_column(Float)
    longitude: Mapped[Optional[float]] = mapped_column(Float)
    # "Coverage area" on the Business profile: service radius in miles picked
    # from WhatsApp's fixed list (1 = "< 1 MI", 5, 10, 20, 30, 50, 100 = "100+ MI").
    # NULL = "Exact location" (the default).
    coverage_radius_miles: Mapped[Optional[int]] = mapped_column(Integer)
    hours_mode: Mapped[str] = mapped_column(String(20), default="always_open", nullable=False)
    hours_schedule: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    timezone: Mapped[str] = mapped_column(String(40), default="UTC", nullable=False)
    is_official_business_account: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    # Business-profile cover photo — Text (holds a base64 data-URL from upload, or
    # an asset path). The circular avatar reuses User.profile_picture_url; the
    # display name reuses User.verified_name.
    cover_photo_url: Mapped[Optional[str]] = mapped_column(Text)
    # India "Business details" compliance fields — gate adding catalogue items.
    # All nullable; the catalogue's "Business details" form fills them in.
    legal_name: Mapped[Optional[str]] = mapped_column(String(200))
    business_type: Mapped[Optional[str]] = mapped_column(String(80))
    customer_care_phone: Mapped[Optional[str]] = mapped_column(String(20))
    customer_care_landline: Mapped[Optional[str]] = mapped_column(String(20))
    customer_care_email: Mapped[Optional[str]] = mapped_column(String(128))
    grievance_officer_name: Mapped[Optional[str]] = mapped_column(String(200))
    grievance_officer_phone: Mapped[Optional[str]] = mapped_column(String(20))
    grievance_officer_landline: Mapped[Optional[str]] = mapped_column(String(20))
    grievance_officer_email: Mapped[Optional[str]] = mapped_column(String(128))

    user: Mapped[User] = relationship(back_populates="business_profile")

    @property
    def business_details_complete(self) -> bool:
        """India "Business details" gate — True once the required compliance
        fields are filled, using real-WhatsApp semantics: business identity
        (legal name, type, address) present; Customer Care has at least one
        phone (mobile or landline) plus an email; the Grievance Officer has a
        name plus at least one contact method. Item creation is blocked until
        then."""

        def _f(value: Optional[str]) -> bool:
            return bool(value and value.strip())

        identity = _f(self.legal_name) and _f(self.business_type) and _f(self.street)
        customer_care = (
            _f(self.customer_care_phone) or _f(self.customer_care_landline)
        ) and _f(self.customer_care_email)
        grievance = _f(self.grievance_officer_name) and (
            _f(self.grievance_officer_phone)
            or _f(self.grievance_officer_landline)
            or _f(self.grievance_officer_email)
        )
        return identity and customer_care and grievance


class UserPreferences(Base):
    __tablename__ = "user_preferences"

    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    theme: Mapped[str] = mapped_column(String(10), default="system", nullable=False)
    # Chat wallpaper: hex colour (e.g. "#0F2424") or NULL for the default
    # WhatsApp wallpaper. "Add WhatsApp doodles" is a separate global toggle.
    wallpaper_url: Mapped[Optional[str]] = mapped_column(String(512))
    wallpaper_doodles: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("1"), nullable=False
    )
    # "standard" | "hd" — media upload quality.
    media_upload_quality: Mapped[str] = mapped_column(
        String(10), default="standard", server_default="standard", nullable=False
    )
    enter_to_send: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    spell_check: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("1"), nullable=False
    )
    replace_text_with_emoji: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("1"), nullable=False
    )
    media_autodownload_photos: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    media_autodownload_videos: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    media_autodownload_audio: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    media_autodownload_documents: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    # ── Settings → Notifications ──
    # Per-category toggles (messages / groups / status): show notifications,
    # show reaction notifications (forced off while show is off), play sound.
    # Defaults mirror WhatsApp Web: show + reactions OFF, sound ON.
    notif_messages_show: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    notif_messages_reactions: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    notif_messages_sound: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("1"), nullable=False
    )
    notif_groups_show: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    notif_groups_reactions: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    notif_groups_sound: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("1"), nullable=False
    )
    notif_status_show: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    notif_status_reactions: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    notif_status_sound: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("1"), nullable=False
    )
    # Global notification toggles on the main Notifications panel.
    notif_show_previews: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("1"), nullable=False
    )
    notif_outgoing_sounds: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    notif_background_sync: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    privacy_last_seen: Mapped[str] = mapped_column(String(20), default="everyone", nullable=False)
    # "everyone" | "same_as_last_seen" — who can see when I'm online.
    privacy_online: Mapped[str] = mapped_column(
        String(20), default="everyone", server_default="everyone", nullable=False
    )
    privacy_profile_photo: Mapped[str] = mapped_column(
        String(20), default="everyone", nullable=False
    )
    privacy_about: Mapped[str] = mapped_column(String(20), default="everyone", nullable=False)
    privacy_status: Mapped[str] = mapped_column(String(20), default="contacts", nullable=False)
    privacy_groups: Mapped[str] = mapped_column(String(20), default="everyone", nullable=False)
    # Contact ids excluded from each "contacts_except" audience.
    privacy_last_seen_excluded: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default="[]", nullable=False
    )
    privacy_profile_photo_excluded: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default="[]", nullable=False
    )
    privacy_about_excluded: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default="[]", nullable=False
    )
    privacy_groups_excluded: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default="[]", nullable=False
    )
    read_receipts_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # "off" | "24h" | "7d" | "90d" — disappearing-messages timer for new chats.
    default_message_timer: Mapped[str] = mapped_column(
        String(8), default="off", server_default="off", nullable=False
    )
    app_lock_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    block_unknown_messages: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    disable_link_previews: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    two_step_pin_set: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped[User] = relationship(back_populates="preferences")
