"""Credit Memo model — stores full credit memo form details."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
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


class CreditMemo(Base):
    """Full credit memo record with all form fields."""

    __tablename__ = "credit_memos"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "credit_memo_number",
            name="uq_credit_memos_company_cm_number",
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

    # Credit memo details
    credit_memo_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    credit_memo_date: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="Open")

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
    tax_rate_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tax_rate_percent: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    shipping_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    total: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    balance_due: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )

    # Location
    location_of_sale: Mapped[str | None] = mapped_column(String(500), nullable=True)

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
    lines: Mapped[list["CreditMemoLine"]] = relationship(
        "CreditMemoLine", back_populates="credit_memo", cascade="all, delete-orphan"
    )


class CreditMemoLine(Base):
    """Line item for a credit memo."""

    __tablename__ = "credit_memo_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    credit_memo_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("credit_memos.id"), nullable=False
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
    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    tax: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Relationships
    credit_memo: Mapped["CreditMemo"] = relationship(
        "CreditMemo", back_populates="lines"
    )
