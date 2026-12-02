"""BankTransaction model for QuickBooks clone banking feed."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class BankTransaction(Base):
    """Represents a bank-feed transaction (pending/posted/excluded)."""

    __tablename__ = "bank_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id"), nullable=False
    )
    account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=False
    )
    txn_date: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    spent: Mapped[float | None] = mapped_column(Float, nullable=True)
    received: Mapped[float | None] = mapped_column(Float, nullable=True)

    # From/To payee
    payee_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    payee_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    customer_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id"), nullable=True
    )
    vendor_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("vendors.id"), nullable=True
    )

    # Categorization
    category: Mapped[str | None] = mapped_column(String(255), nullable=True)
    category_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=True
    )

    # Match/status
    match_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="none"
    )
    match_description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )
    action_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="Post"
    )
    has_rule: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    applied_rule_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("bank_rules.id", ondelete="SET NULL"), nullable=True
    )
    post_method: Mapped[str | None] = mapped_column(String(30), nullable=True)
    billable_customer_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id"), nullable=True
    )
    has_attachment: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    comment_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    memo: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    company: Mapped["Company"] = relationship("Company")  # noqa: F821
    account: Mapped["Account"] = relationship(  # noqa: F821
        "Account", foreign_keys=[account_id]
    )
    category_account: Mapped["Account | None"] = relationship(  # noqa: F821
        "Account", foreign_keys=[category_account_id]
    )
    customer: Mapped["Customer | None"] = relationship(  # noqa: F821
        "Customer", foreign_keys=[customer_id]
    )
    billable_customer: Mapped["Customer | None"] = relationship(  # noqa: F821
        "Customer", foreign_keys=[billable_customer_id]
    )
    vendor: Mapped["Vendor | None"] = relationship("Vendor")  # noqa: F821
    split_lines: Mapped[list["BankTransactionSplitLine"]] = relationship(
        "BankTransactionSplitLine", back_populates="bank_transaction", cascade="all, delete-orphan"
    )


class BankTransactionSplitLine(Base):
    """A single line in a split bank transaction."""

    __tablename__ = "bank_transaction_split_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bank_transaction_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("bank_transactions.id"), nullable=False
    )
    line_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="category"
    )
    category: Mapped[str | None] = mapped_column(String(255), nullable=True)
    category_account_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    item_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    item_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    qty: Mapped[float | None] = mapped_column(Float, nullable=True)
    rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    bank_transaction: Mapped["BankTransaction"] = relationship(
        "BankTransaction", back_populates="split_lines"
    )
