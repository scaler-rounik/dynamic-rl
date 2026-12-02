"""Billing models: subscription, plan tier catalog, payment method."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import (
    BillingFrequency,
    PlanFamily,
    PlanVolumeBand,
    SubscriptionStatus,
)

MONEY = Numeric(14, 2)


class PlanTier(Base):
    """Bounded purchasable catalog: {family} x {volume band} x {billing frequency}."""

    __tablename__ = "plan_tier"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    family: Mapped[PlanFamily] = mapped_column(
        Enum(PlanFamily, native_enum=False, length=16)
    )
    volume_band: Mapped[PlanVolumeBand] = mapped_column(
        Enum(PlanVolumeBand, native_enum=False, length=8)
    )
    monthly_transaction_cap: Mapped[int] = mapped_column(Integer)
    billing_frequency: Mapped[BillingFrequency] = mapped_column(
        Enum(BillingFrequency, native_enum=False, length=16)
    )
    price: Mapped[float] = mapped_column(MONEY)  # per-year price
    is_recommended: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class PaymentMethod(Base):
    """Card on file for TaxJar invoices."""

    __tablename__ = "payment_method"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    card_last4: Mapped[str] = mapped_column(String(4))
    exp_month: Mapped[int] = mapped_column(Integer)
    exp_year: Mapped[int] = mapped_column(Integer)
    postal_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class Subscription(Base):
    """Active plan + billing frequency. Account is on trial by default."""

    __tablename__ = "subscription"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_profile_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("business_profile.id"), nullable=True, index=True
    )
    plan_family: Mapped[PlanFamily] = mapped_column(
        Enum(PlanFamily, native_enum=False, length=16), default=PlanFamily.starter
    )
    plan_tier_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("plan_tier.id"), nullable=True
    )
    billing_frequency: Mapped[BillingFrequency] = mapped_column(
        Enum(BillingFrequency, native_enum=False, length=16),
        default=BillingFrequency.annual,
    )
    status: Mapped[SubscriptionStatus] = mapped_column(
        Enum(SubscriptionStatus, native_enum=False, length=16),
        default=SubscriptionStatus.trial,
    )
    trial_ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    flex_fee_ack: Mapped[bool] = mapped_column(Boolean, default=False)
    payment_method_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("payment_method.id"), nullable=True
    )
    activated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    plan_tier: Mapped[Optional["PlanTier"]] = relationship("PlanTier")
    payment_method: Mapped[Optional["PaymentMethod"]] = relationship("PaymentMethod")


__all__ = [
    "PlanTier",
    "PaymentMethod",
    "Subscription",
]
