"""Account-level models: user, business profile, addresses, linked accounts,
API tokens, security settings, and AutoFile bank account.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import (
    BankAccountType,
    PlanFamily,
    UserRole,
    UserStatus,
)

if TYPE_CHECKING:
    from datetime import date

    from app.models.nexus import NexusAddress
    from app.models.transaction import Transaction


class Address(Base):
    """Reusable address used by business profile, nexus, and transactions."""

    __tablename__ = "address"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    street1: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    street2: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    city: Mapped[str] = mapped_column(String(120))
    state: Mapped[str] = mapped_column(String(10))
    zip: Mapped[str] = mapped_column(String(20))
    country: Mapped[str] = mapped_column(String(2), default="US")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class BusinessProfile(Base):
    """1:1 with the account. Holds default ship-from + billing addresses."""

    __tablename__ = "business_profile"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_name: Mapped[str] = mapped_column(String(255))
    federal_tax_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    default_ship_from_address_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("address.id"), nullable=True
    )
    billing_address_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("address.id"), nullable=True
    )
    plan: Mapped[PlanFamily] = mapped_column(
        Enum(PlanFamily, native_enum=False, length=32), default=PlanFamily.starter
    )
    trial_ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Notification preferences (Account → Notification preferences section).
    notify_due_date_reminders: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_linked_account_disconnect: Mapped[bool] = mapped_column(Boolean, default=True)

    # Account-level AutoFile bank remittance (shared across all enrollments).
    autofile_account_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    autofile_routing_number: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    autofile_account_type: Mapped[Optional[BankAccountType]] = mapped_column(
        Enum(BankAccountType, native_enum=False, length=16), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    default_ship_from_address: Mapped[Optional["Address"]] = relationship(
        "Address", foreign_keys=[default_ship_from_address_id]
    )
    billing_address: Mapped[Optional["Address"]] = relationship(
        "Address", foreign_keys=[billing_address_id]
    )


class User(Base):
    """Account owner plus invited team members."""

    __tablename__ = "user"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_profile_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("business_profile.id"), nullable=True, index=True
    )
    first_name: Mapped[str] = mapped_column(String(120))
    last_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, native_enum=False, length=16), default=UserRole.owner
    )
    status: Mapped[UserStatus] = mapped_column(
        Enum(UserStatus, native_enum=False, length=16), default=UserStatus.active
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class LinkedAccount(Base):
    """Cart / marketplace integration connected to the account."""

    __tablename__ = "linked_account"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_profile_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("business_profile.id"), nullable=True, index=True
    )
    provider: Mapped[str] = mapped_column(String(32))
    display_name: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(32), default="connected")
    is_pro_only: Mapped[bool] = mapped_column(Boolean, default=False)
    last_import_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    transactions: Mapped[list["Transaction"]] = relationship(
        "Transaction", back_populates="linked_account"
    )


class ApiToken(Base):
    """Live / sandbox API tokens on the account."""

    __tablename__ = "api_token"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_profile_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("business_profile.id"), nullable=True, index=True
    )
    environment: Mapped[str] = mapped_column(String(16))  # live | sandbox
    token: Mapped[str] = mapped_column(String(128))
    generated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SecuritySettings(Base):
    """1:1 with the account. Password reset + 2FA state."""

    __tablename__ = "security_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_profile_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("business_profile.id"), nullable=True, index=True
    )
    two_factor_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    recovery_keys: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array
    password_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


__all__ = [
    "Address",
    "BusinessProfile",
    "User",
    "LinkedAccount",
    "ApiToken",
    "SecuritySettings",
]
