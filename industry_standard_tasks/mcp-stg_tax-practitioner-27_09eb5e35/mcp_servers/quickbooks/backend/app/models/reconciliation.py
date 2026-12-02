"""Reconciliation models for account reconciliation."""

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Reconciliation(Base):
    """A reconciliation session for an account."""

    __tablename__ = "reconciliations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=False
    )
    statement_date: Mapped[str] = mapped_column(String(20), nullable=False)
    statement_balance: Mapped[float] = mapped_column(Float, nullable=False)
    beginning_balance: Mapped[float] = mapped_column(Float, nullable=False)
    cleared_balance: Mapped[float | None] = mapped_column(Float, nullable=True)
    difference: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="in_progress"
    )
    completed_date: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Service charge fields
    service_charge_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    service_charge_amount: Mapped[float] = mapped_column(Float, default=0, nullable=True)
    service_charge_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=True
    )

    # Interest earned fields
    interest_earned_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    interest_earned_amount: Mapped[float] = mapped_column(
        Float, default=0, nullable=True
    )
    interest_earned_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=True
    )

    # Finance charge fields
    finance_charge_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    finance_charge_amount: Mapped[float] = mapped_column(
        Float, default=0, nullable=True
    )
    finance_charge_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=True
    )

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
    items: Mapped[list["ReconciliationItem"]] = relationship(
        "ReconciliationItem", back_populates="reconciliation", cascade="all, delete-orphan"
    )


class ReconciliationItem(Base):
    """A single transaction item within a reconciliation."""

    __tablename__ = "reconciliation_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reconciliation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reconciliations.id", ondelete="CASCADE"), nullable=False
    )
    register_transaction_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("register_transactions.id"), nullable=False
    )
    is_cleared: Mapped[int] = mapped_column(Integer, default=0, nullable=True)
    cleared_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    # Relationships
    reconciliation: Mapped["Reconciliation"] = relationship(
        "Reconciliation", back_populates="items"
    )
    register_transaction: Mapped["RegisterTransaction"] = relationship(  # noqa: F821
        "RegisterTransaction"
    )
