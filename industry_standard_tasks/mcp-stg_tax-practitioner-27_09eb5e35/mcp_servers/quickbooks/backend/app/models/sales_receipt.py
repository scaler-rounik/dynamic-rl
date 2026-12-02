"""SalesReceipt model — stores full sales receipt form details."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class SalesReceipt(Base):
    __tablename__ = "sales_receipts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, ForeignKey("companies.id"), nullable=False)
    transaction_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("transactions.id"), nullable=True)

    # Customer
    customer_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("customers.id"), nullable=True)
    customer_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    customer_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    send_later: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    bill_to: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Receipt details
    receipt_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    receipt_date: Mapped[str] = mapped_column(String(20), nullable=False)
    location_of_sale: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="Saved")

    # Payment
    payment_method_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("payment_methods.id"), nullable=True)
    payment_method_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    deposit_to_account_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("accounts.id"), nullable=True)
    deposit_to_account_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reference_no: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Financials
    subtotal: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    discount_value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    discount_type: Mapped[str] = mapped_column(String(20), default="percent", nullable=False)
    discount_after_tax: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    tax_rate_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tax_rate_percent: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tax_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    amount_received: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    balance_due: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    # Messages
    message_on_receipt: Mapped[str | None] = mapped_column(Text, nullable=True)
    message_on_statement: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    lines: Mapped[list["SalesReceiptLine"]] = relationship(
        "SalesReceiptLine", back_populates="sales_receipt", cascade="all, delete-orphan"
    )


class SalesReceiptLine(Base):
    __tablename__ = "sales_receipt_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sales_receipt_id: Mapped[int] = mapped_column(Integer, ForeignKey("sales_receipts.id"), nullable=False)
    line_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    item_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("items.id"), nullable=True)
    item_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    unit_price: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tax: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    sales_receipt: Mapped["SalesReceipt"] = relationship("SalesReceipt", back_populates="lines")
