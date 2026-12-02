"""Contact model — everyone the business owner converses with."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Contact(Base):
    __tablename__ = "contacts"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "jid", name="uq_contact_owner_jid"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    jid: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    phone_e164: Mapped[Optional[str]] = mapped_column(String(20), index=True)
    # 2-letter ISO country code (e.g. "US", "CA") of the country selected when
    # this contact was created/edited. Stored explicitly because the dial
    # prefix alone is ambiguous: +1 maps to US, CA, DO, PR, etc., and the
    # client's matchCountry() used to silently pick the first alphabetical
    # match (Canada) for every +1 number. Nullable so legacy/imported rows
    # can fall back to phone-prefix derivation.
    country_iso: Mapped[Optional[str]] = mapped_column(String(2), nullable=True)
    saved_name: Mapped[Optional[str]] = mapped_column(String(80))
    # Stored separately so the edit form can round-trip a First name that
    # contains spaces (e.g. "awdawd 123") — splitting saved_name on
    # whitespace at read time would move the trailing token into Last name.
    first_name: Mapped[Optional[str]] = mapped_column(String(80))
    last_name: Mapped[Optional[str]] = mapped_column(String(80))
    push_name: Mapped[Optional[str]] = mapped_column(String(80))
    about: Mapped[Optional[str]] = mapped_column(String(139))
    profile_picture_url: Mapped[Optional[str]] = mapped_column(String(512))
    is_business: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    is_my_contact: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    # When True, this contact's status updates are muted and surface under the
    # "Hidden" section of the Status panel instead of Recent/Viewed.
    status_muted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    is_wa_contact: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_state: Mapped[str] = mapped_column(String(16), default="unknown", nullable=False)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
