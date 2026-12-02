"""Nexus, filing, economic-nexus, AutoFile, and state-summary models."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import (
    AutofileEnrollmentStatus,
    EconomicNexusStatus,
    FilingFrequency,
    FilingSource,
    TaxSource,
)

if TYPE_CHECKING:
    from app.models.account import Address

MONEY = Numeric(14, 2)


class NexusState(Base):
    """Per-state registration + filing config. Drives dashboard tiles."""

    __tablename__ = "nexus_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    state: Mapped[str] = mapped_column(String(2), unique=True, index=True)
    has_nexus: Mapped[bool] = mapped_column(Boolean, default=False)
    established_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    # Date nexus was removed in this state (null = active). When set, the overview
    # shows the "nexus removed" state with a Reinstate button.
    nexus_removed_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    # The reason selected when nexus was removed (null = active / never removed).
    nexus_removal_reason: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    business_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    state_tax_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    license_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    license_effective_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    filing_frequency: Mapped[Optional[FilingFrequency]] = mapped_column(
        Enum(FilingFrequency, native_enum=False, length=16), nullable=True
    )
    # A payment-schedule change scheduled to take effect on a future date.
    scheduled_frequency: Mapped[Optional[FilingFrequency]] = mapped_column(
        Enum(FilingFrequency, native_enum=False, length=16), nullable=True
    )
    scheduled_frequency_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    # A business-name change scheduled to take effect on a future date.
    scheduled_business_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    scheduled_business_name_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    # A freight-taxability change scheduled to take effect on a future date.
    scheduled_shipping_taxable: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    scheduled_shipping_taxable_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    api_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    is_collecting: Mapped[bool] = mapped_column(Boolean, default=False)
    tax_source: Mapped[Optional[TaxSource]] = mapped_column(
        Enum(TaxSource, native_enum=False, length=16), nullable=True
    )
    shipping_taxable: Mapped[bool] = mapped_column(Boolean, default=False)
    next_filing_due: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    autofile_enrolled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    addresses: Mapped[list["NexusAddress"]] = relationship(
        "NexusAddress", back_populates="nexus_state"
    )
    filings: Mapped[list["Filing"]] = relationship("Filing", back_populates="nexus_state")


class NexusAddress(Base):
    """Origin/destination address per nexus state."""

    __tablename__ = "nexus_address"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nexus_state_id: Mapped[int] = mapped_column(
        ForeignKey("nexus_state.id"), index=True
    )
    address_id: Mapped[int] = mapped_column(ForeignKey("address.id"))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    tax_source: Mapped[Optional[TaxSource]] = mapped_column(
        Enum(TaxSource, native_enum=False, length=16), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    nexus_state: Mapped["NexusState"] = relationship(
        "NexusState", back_populates="addresses"
    )
    address: Mapped["Address"] = relationship("Address")


class PayPeriod(Base):
    """A named filing period offered on the Record-a-filing form.

    Mirrors TaxJar's ``pay_period_id``: each period has a display name
    ("Fiscal Year 2025-2026", "May 2026"), a due date, and is scoped to a
    ``district_id`` so the form only offers a state's own periods.
    """

    __tablename__ = "pay_period"
    # A district's period names are unique, so a concurrent on-demand extension
    # can't insert the same (district, month) twice — the loser hits this and is
    # handled gracefully instead of duplicating the row.
    __table_args__ = (
        UniqueConstraint("district_id", "name", name="uq_pay_period_district_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    district_id: Mapped[int] = mapped_column(Integer, index=True)
    name: Mapped[str] = mapped_column(String(64))
    # Null for schedules the reference leaves without a due date (fiscal/annual).
    due_by: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    # Whether this period has already been closed/paid (drives "(Completed)").
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    # Lower sort_order = shown first (most recent period at the top).
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Filing(Base):
    """Recorded/paid state return (Filing History)."""

    __tablename__ = "filing"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nexus_state_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("nexus_state.id"), nullable=True, index=True
    )
    state: Mapped[str] = mapped_column(String(2), index=True)
    district_id: Mapped[int] = mapped_column(Integer, index=True, default=0)
    pay_period_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("pay_period.id"), nullable=True, index=True
    )
    tax_period: Mapped[str] = mapped_column(String(64))  # display name, e.g. "May 2026"
    due_by: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    tax_amount_paid: Mapped[float] = mapped_column(MONEY, default=0)
    discount: Mapped[float] = mapped_column(MONEY, default=0)
    filed_on: Mapped[date] = mapped_column(Date)
    description: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    close_period: Mapped[bool] = mapped_column(Boolean, default=True)
    return_copy_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    source: Mapped[FilingSource] = mapped_column(
        Enum(FilingSource, native_enum=False, length=16), default=FilingSource.manual
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    nexus_state: Mapped[Optional["NexusState"]] = relationship(
        "NexusState", back_populates="filings"
    )
    pay_period: Mapped[Optional["PayPeriod"]] = relationship("PayPeriod")


class EconomicNexusResult(Base):
    """Threshold evaluation per state (Pro)."""

    __tablename__ = "economic_nexus_result"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    state: Mapped[str] = mapped_column(String(2), unique=True, index=True)
    status: Mapped[EconomicNexusStatus] = mapped_column(
        Enum(EconomicNexusStatus, native_enum=False, length=16),
        default=EconomicNexusStatus.not_met,
    )
    sales_amount: Mapped[float] = mapped_column(MONEY, default=0)
    transaction_count: Mapped[int] = mapped_column(Integer, default=0)
    threshold_amount: Mapped[float] = mapped_column(MONEY, default=0)
    threshold_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AutofileEnrollment(Base):
    """Per-state enrollment in TaxJar's automated filing service."""

    __tablename__ = "autofile_enrollment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nexus_state_id: Mapped[int] = mapped_column(
        ForeignKey("nexus_state.id"), unique=True, index=True
    )
    status: Mapped[AutofileEnrollmentStatus] = mapped_column(
        Enum(AutofileEnrollmentStatus, native_enum=False, length=16),
        default=AutofileEnrollmentStatus.not_enrolled,
    )
    cost_per_filing: Mapped[float] = mapped_column(MONEY, default=55.00)
    enrolled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class StateSummary(Base):
    """Per (state, period) report header: actual collected + expected due views."""

    __tablename__ = "state_summary"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    state: Mapped[str] = mapped_column(String(2), index=True)
    period: Mapped[str] = mapped_column(String(7), index=True)  # YYYY-MM
    view: Mapped[str] = mapped_column(String(16))  # actual | expected

    gross_sales: Mapped[float] = mapped_column(MONEY, default=0)
    marketplace_sales: Mapped[float] = mapped_column(MONEY, default=0)
    deductions_exemptions: Mapped[float] = mapped_column(MONEY, default=0)
    sales_subject_to_state_tax: Mapped[float] = mapped_column(MONEY, default=0)
    sales_subject_to_local_tax: Mapped[float] = mapped_column(MONEY, default=0)
    state_local_total: Mapped[float] = mapped_column(MONEY, default=0)
    payments_made: Mapped[float] = mapped_column(MONEY, default=0)
    min_or_expected_due: Mapped[float] = mapped_column(MONEY, default=0)
    timely_filing_discount: Mapped[float] = mapped_column(MONEY, default=0)
    # Category → amount breakdown shown in the Deductions/Exemptions tooltip
    # (e.g. {"Shipping": 12.0, "Government Entity Exempt": 54.0}). [] = none.
    deductions_breakdown: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # --- Per-template numeric splits (nullable; NULL = not applicable to this
    # state's template, distinct from a genuine $0.00). Each recipe reads only
    # the columns its family needs. See services/summary_templates*.py. ---
    exclusions: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)  # FL/IL/RI/AK/MS
    state_tax: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)  # explicit state-tax $
    county_tax: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)  # CA
    district_tax: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)  # CA
    district_taxable_sales: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)  # CA
    # Hawaii general-excise regime.
    wholesaling_sales: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)
    wholesaling_tax: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)
    retailing_sales: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)
    retailing_tax: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)
    # Grocery / reduced-rate split (AL/UT/MS/ME/MD/NC food rate).
    grocery_taxable_sales: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)
    grocery_tax: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)
    # Washington B&O tax (expected view only).
    bo_retailing_sales: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)
    bo_retailing_tax: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)
    bo_wholesaling_sales: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)
    bo_wholesaling_tax: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)
    bo_services_sales: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)
    bo_services_tax: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)
    bo_credit: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)
    bo_total: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)
    # Per-state footer credit/discount lines.
    service_fee: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)  # CO
    vendor_compensation: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)  # GA/KY/LA/WY
    dealer_discount: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)  # VA
    collection_allowance: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)  # FL/SC/IN/SD/NV
    seller_discount: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)  # UT
    grocery_discount: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)  # UT
    vendor_collection_credit: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)  # NY
    accounting_credit: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)  # AZ
    excess_accounting_credit: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)  # AZ
    # Generic per-state expected credit line (label + amount) for the ~30 states
    # whose only expected-tab extra is one named discount.
    credit_amount: Mapped[Optional[float]] = mapped_column(MONEY, nullable=True)
    credit_label: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    jurisdictions: Mapped[list["StateSummaryJurisdiction"]] = relationship(
        "StateSummaryJurisdiction", back_populates="summary"
    )
    section_rows: Mapped[list["StateSummarySectionRow"]] = relationship(
        "StateSummarySectionRow", back_populates="summary"
    )


class StateSummaryJurisdiction(Base):
    """Per-jurisdiction breakdown row under a state summary."""

    __tablename__ = "state_summary_jurisdiction"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    state_summary_id: Mapped[int] = mapped_column(
        ForeignKey("state_summary.id"), index=True
    )
    jurisdiction_code: Mapped[str] = mapped_column(String(32))
    jurisdiction_name: Mapped[str] = mapped_column(String(255))
    total_sales: Mapped[float] = mapped_column(MONEY, default=0)
    deductions: Mapped[float] = mapped_column(MONEY, default=0)
    tax_rate: Mapped[float] = mapped_column(Numeric(6, 4), default=0)
    taxable_sales: Mapped[float] = mapped_column(MONEY, default=0)
    tax_amount: Mapped[float] = mapped_column(MONEY, default=0)  # collected | due

    summary: Mapped["StateSummary"] = relationship(
        "StateSummary", back_populates="jurisdictions"
    )


class StateSummarySectionRow(Base):
    """A row inside a template section (schedule/matrix/business-code table).

    Generic/combined/state-only states use ``StateSummaryJurisdiction``; families
    with wide or variable-column tables (AZ counties/cities, LA parish schedule,
    SC local-tax matrix, FL surtax groups, WA B&O block, NY Schedule H) store
    their rows here. Variable columns live in ``values_json`` keyed by the
    section's ``TableColumn.key`` so we avoid dozens of nullable columns.
    """

    __tablename__ = "state_summary_section_row"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    state_summary_id: Mapped[int] = mapped_column(
        ForeignKey("state_summary.id"), index=True
    )
    section_id: Mapped[str] = mapped_column(String(32))  # "local","counties","parish",...
    group_title: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_total: Mapped[bool] = mapped_column(Boolean, default=False)
    label: Mapped[str] = mapped_column(String(255), default="")
    code: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    rate: Mapped[Optional[float]] = mapped_column(Numeric(6, 4), nullable=True)
    values_json: Mapped[dict] = mapped_column(JSON, default=dict)

    summary: Mapped["StateSummary"] = relationship(
        "StateSummary", back_populates="section_rows"
    )


__all__ = [
    "NexusState",
    "NexusAddress",
    "Filing",
    "EconomicNexusResult",
    "AutofileEnrollment",
    "StateSummary",
    "StateSummaryJurisdiction",
    "StateSummarySectionRow",
]
