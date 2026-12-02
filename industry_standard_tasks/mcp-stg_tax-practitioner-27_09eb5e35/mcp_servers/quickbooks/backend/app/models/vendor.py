"""Vendor model for QuickBooks clone."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Vendor(Base):
    """Represents a vendor / supplier."""

    __tablename__ = "vendors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id"), nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    company_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    billing_address_line1: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    billing_address_city: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    billing_address_state: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    billing_address_zip: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )
    billing_address_country: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    balance: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    ein: Mapped[str | None] = mapped_column(String(20), nullable=True)
    track_1099: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Name fields
    title: Mapped[str | None] = mapped_column(String(20), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    middle_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    suffix: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Contact fields
    mobile_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    fax: Mapped[str | None] = mapped_column(String(50), nullable=True)
    other_phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    name_to_print_on_checks: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    # Address fields
    street_address_1: Mapped[str | None] = mapped_column(String(255), nullable=True)
    street_address_2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    zip_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Notes
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Bill Pay ACH info
    bank_account_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    routing_number: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # Additional info
    billing_rate: Mapped[str | None] = mapped_column(String(50), nullable=True)
    terms: Mapped[str | None] = mapped_column(String(100), nullable=True)
    account_no: Mapped[str | None] = mapped_column(String(100), nullable=True)
    default_expense_category_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=True
    )
    opening_balance: Mapped[str | None] = mapped_column(String(50), nullable=True)
    opening_balance_date: Mapped[str | None] = mapped_column(String(20), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    company: Mapped["Company"] = relationship(  # noqa: F821
        "Company", back_populates="vendors"
    )
