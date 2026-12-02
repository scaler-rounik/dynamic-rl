"""Refund Receipt model — stores full refund receipt form details."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class RefundReceipt(Base):
    """Full refund receipt record with all form fields."""

    __tablename__ = "refund_receipts"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "refund_receipt_number",
            name="uq_refund_receipts_company_rr_number",
        ),
    )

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

    # Refund receipt details
    refund_receipt_number: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
    refund_receipt_date: Mapped[str] = mapped_column(String(20), nullable=False)
    location_of_sale: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="Saved")

    # Payment / Refund method
    payment_method_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("payment_methods.id"), nullable=True
    )
    payment_method_name: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    refund_from_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=True
    )
    refund_from_account_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    check_no: Mapped[str | None] = mapped_column(String(50), nullable=True)
    print_later: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    # Financials
    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    discount_value: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    discount_type: Mapped[str] = mapped_column(
        String(20), default="percent", nullable=False
    )
    discount_after_tax: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    tax_rate_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tax_rate_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("0.00"), nullable=False
    )
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    tax_amount_manual: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    total: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    balance_due: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )

    # Notes
    note_to_customer: Mapped[str | None] = mapped_column(Text, nullable=True)
    memo_on_statement: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    lines: Mapped[list["RefundReceiptLine"]] = relationship(
        "RefundReceiptLine",
        back_populates="refund_receipt",
        cascade="all, delete-orphan",
    )


class RefundReceiptLine(Base):
    """Line item for a refund receipt."""

    __tablename__ = "refund_receipt_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    refund_receipt_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("refund_receipts.id"), nullable=False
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
    quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    tax: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Relationships
    refund_receipt: Mapped["RefundReceipt"] = relationship(
        "RefundReceipt", back_populates="lines"
    )
