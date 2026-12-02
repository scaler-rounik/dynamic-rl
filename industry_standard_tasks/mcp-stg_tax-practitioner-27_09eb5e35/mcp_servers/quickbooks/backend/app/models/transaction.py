"""Transaction and TransactionLine models for QuickBooks clone."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Transaction(Base):
    """Represents a financial transaction (invoice, expense, bill, payment, etc.)."""

    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id"), nullable=False
    )
    txn_type: Mapped[str] = mapped_column(String(50), nullable=False)
    txn_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    txn_date: Mapped[str] = mapped_column(String(20), nullable=False)
    due_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    customer_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id"), nullable=True
    )
    vendor_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("vendors.id"), nullable=True
    )
    account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=True
    )
    subtotal: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tax_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    balance_due: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str | None] = mapped_column(String(100), nullable=True)
    memo: Mapped[str | None] = mapped_column(String(500), nullable=True)
    category: Mapped[str | None] = mapped_column(String(255), nullable=True)
    payee_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    delivery_method: Mapped[str | None] = mapped_column(String(50), nullable=True)
    fulfillment_status: Mapped[str | None] = mapped_column(String(100), nullable=True)
    sent_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    sent_to: Mapped[str | None] = mapped_column(String(500), nullable=True)
    sent_cc: Mapped[str | None] = mapped_column(String(500), nullable=True)
    sent_bcc: Mapped[str | None] = mapped_column(String(500), nullable=True)
    class_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    location: Mapped[str | None] = mapped_column(String(100), nullable=True)
    payment_method_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reference_no: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_txn_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    company: Mapped["Company"] = relationship(  # noqa: F821
        "Company", back_populates="transactions"
    )
    customer: Mapped["Customer | None"] = relationship("Customer")  # noqa: F821
    vendor: Mapped["Vendor | None"] = relationship("Vendor")  # noqa: F821
    account: Mapped["Account | None"] = relationship("Account")  # noqa: F821
    lines: Mapped[list["TransactionLine"]] = relationship(
        "TransactionLine", back_populates="transaction", cascade="all, delete-orphan"
    )


class TransactionLine(Base):
    """Represents a single line item within a transaction."""

    __tablename__ = "transaction_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("transactions.id"), nullable=False
    )
    line_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    item_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("items.id"), nullable=True
    )
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    quantity: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=True
    )
    category: Mapped[str | None] = mapped_column(String(255), nullable=True)
    billable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    tax: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    customer_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id"), nullable=True
    )
    customer_name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Relationships
    transaction: Mapped["Transaction"] = relationship(
        "Transaction", back_populates="lines"
    )
    item: Mapped["Item | None"] = relationship("Item")  # noqa: F821
    account: Mapped["Account | None"] = relationship("Account")  # noqa: F821
    customer: Mapped["Customer | None"] = relationship("Customer")  # noqa: F821
