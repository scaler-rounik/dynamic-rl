"""Invoice model — stores full invoice form details."""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Invoice(Base):
    """Full invoice record with all form fields."""

    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint(
            "company_id", "invoice_number", name="uq_invoices_company_invoice_number"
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
    ship_to: Mapped[str | None] = mapped_column(Text, nullable=True)
    ship_via: Mapped[str | None] = mapped_column(String(100), nullable=True)
    shipping_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    tracking_no: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Invoice details
    invoice_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    terms: Mapped[str | None] = mapped_column(String(50), nullable=True)
    invoice_date: Mapped[str] = mapped_column(String(20), nullable=False)
    due_date: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="Draft")

    # Financials
    subtotal: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    discount_value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    discount_type: Mapped[str] = mapped_column(
        String(20), default="percent", nullable=False
    )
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
    deposit_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    deposit_payment_method: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    deposit_reference_no: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    deposit_to_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=True
    )
    deposit_to_account_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    balance_due: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    # Payment
    payment_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Notes
    note_to_customer: Mapped[str | None] = mapped_column(Text, nullable=True)
    internal_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    memo_on_statement: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    lines: Mapped[list["InvoiceLine"]] = relationship(
        "InvoiceLine", back_populates="invoice", cascade="all, delete-orphan"
    )
    attachments: Mapped[list["InvoiceAttachment"]] = relationship(
        "InvoiceAttachment", back_populates="invoice", cascade="all, delete-orphan"
    )


class InvoiceLine(Base):
    """Line item for an invoice."""

    __tablename__ = "invoice_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoices.id"), nullable=False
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
    service_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    unit_price: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    tax: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Relationships
    invoice: Mapped["Invoice"] = relationship("Invoice", back_populates="lines")


class InvoiceAttachment(Base):
    """A file attached to an invoice (jpg/png/pdf). Stores the served path only —
    the bytes live on the backend filesystem (see upload_service)."""

    __tablename__ = "invoice_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoices.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    url: Mapped[str] = mapped_column(String(512), nullable=False)
    size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    attach_to_email: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    # Relationships
    invoice: Mapped["Invoice"] = relationship("Invoice", back_populates="attachments")
