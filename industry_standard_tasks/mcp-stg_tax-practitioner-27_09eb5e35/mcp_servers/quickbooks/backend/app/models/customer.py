"""Customer model for QuickBooks clone."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Customer(Base):
    """Represents a customer."""

    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id"), nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str | None] = mapped_column(String(16), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    middle_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    suffix: Mapped[str | None] = mapped_column(String(16), nullable=True)
    company_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    cc_email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    bcc_email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    other_phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    billing_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    billing_street1: Mapped[str | None] = mapped_column(String(255), nullable=True)
    billing_street2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    billing_city: Mapped[str | None] = mapped_column(String(255), nullable=True)
    billing_state: Mapped[str | None] = mapped_column(String(255), nullable=True)
    billing_zip: Mapped[str | None] = mapped_column(String(30), nullable=True)
    billing_country: Mapped[str | None] = mapped_column(String(255), nullable=True)
    shipping_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    shipping_street1: Mapped[str | None] = mapped_column(String(255), nullable=True)
    shipping_street2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    shipping_city: Mapped[str | None] = mapped_column(String(255), nullable=True)
    shipping_state: Mapped[str | None] = mapped_column(String(255), nullable=True)
    shipping_zip: Mapped[str | None] = mapped_column(String(30), nullable=True)
    shipping_country: Mapped[str | None] = mapped_column(String(255), nullable=True)
    shipping_same_as_billing: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mobile: Mapped[str | None] = mapped_column(String(50), nullable=True)
    fax: Mapped[str | None] = mapped_column(String(50), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(4000), nullable=True)
    check_name: Mapped[str | None] = mapped_column(String(110), nullable=True)
    balance: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    payment_terms: Mapped[str | None] = mapped_column(String(50), nullable=True)
    primary_payment_method: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    sales_form_delivery: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    language: Mapped[str] = mapped_column(
        String(50), default="English", nullable=False
    )
    credit_limit: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    email_marketing_consent: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    bill_parent_customer: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    customer_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    exemption_details: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_taxable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    default_tax_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    opening_balance: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    opening_balance_date: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_sub_customer: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    parent_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id"), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    company: Mapped["Company"] = relationship(  # noqa: F821
        "Company", back_populates="customers"
    )
    parent: Mapped["Customer | None"] = relationship(
        "Customer", remote_side=[id], backref="sub_customers"
    )
