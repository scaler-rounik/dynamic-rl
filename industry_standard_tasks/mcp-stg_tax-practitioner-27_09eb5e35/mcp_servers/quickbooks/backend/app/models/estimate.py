"""Estimate model — stores full estimate form details."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Estimate(Base):
    """Full estimate record with all form fields."""

    __tablename__ = "estimates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id"), nullable=False
    )
    transaction_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("transactions.id"), nullable=True
    )

    # Customer
    customer_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id"), nullable=True
    )
    customer_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    customer_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    bill_to: Mapped[str | None] = mapped_column(Text, nullable=True)
    ship_to: Mapped[str | None] = mapped_column(Text, nullable=True)
    ship_via: Mapped[str | None] = mapped_column(String(100), nullable=True)
    shipping_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    tracking_no: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Estimate details
    estimate_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    terms: Mapped[str | None] = mapped_column(String(50), nullable=True)
    estimate_date: Mapped[str] = mapped_column(String(20), nullable=False)
    expiration_date: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="Pending")
    accepted_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    accepted_date: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Financials
    subtotal: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    discount_value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    discount_type: Mapped[str] = mapped_column(
        String(20), default="percent", nullable=False
    )
    discount_after_tax: Mapped[bool] = mapped_column(default=False, nullable=False)
    tax_rate_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tax_rate_percent: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tax_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tax_manual_override: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    tax_manual_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tax_manual_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tax_manual_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    shipping_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    # Notes
    note_to_customer: Mapped[str | None] = mapped_column(Text, nullable=True)
    internal_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    memo_on_statement: Mapped[str | None] = mapped_column(Text, nullable=True)
    payment_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    lines: Mapped[list["EstimateLine"]] = relationship(
        "EstimateLine", back_populates="estimate", cascade="all, delete-orphan"
    )


class EstimateLine(Base):
    """Line item for an estimate."""

    __tablename__ = "estimate_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    estimate_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("estimates.id"), nullable=False
    )
    line_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    line_type: Mapped[str] = mapped_column(
        String(20), default="item", nullable=False
    )
    item_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("items.id"), nullable=True
    )
    item_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sku: Mapped[str | None] = mapped_column(String(100), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    unit_price: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    service_date: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Relationships
    estimate: Mapped["Estimate"] = relationship("Estimate", back_populates="lines")
