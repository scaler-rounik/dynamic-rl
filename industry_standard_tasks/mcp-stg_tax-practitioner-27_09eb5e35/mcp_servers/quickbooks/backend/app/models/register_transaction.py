"""RegisterTransaction model for bank register entries."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class RegisterTransaction(Base):
    """A transaction entry in an account's register."""

    __tablename__ = "register_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id"), nullable=False
    )
    account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=False
    )
    txn_date: Mapped[str] = mapped_column(String(20), nullable=False)
    ref_no: Mapped[str | None] = mapped_column(String(50), nullable=True)
    txn_type: Mapped[str] = mapped_column(String(50), nullable=False)
    payee: Mapped[str | None] = mapped_column(String(255), nullable=True)
    account_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    memo: Mapped[str | None] = mapped_column(String(500), nullable=True)
    payment: Mapped[float | None] = mapped_column(Float, nullable=True)
    deposit: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_reconciled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Not unique: a posting transaction holds two rows, one per side of the
    # entry — the register it sits on and the account it posts against.
    transaction_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("transactions.id"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    # Relationships
    company: Mapped["Company"] = relationship("Company")  # noqa: F821
    account: Mapped["Account"] = relationship("Account")  # noqa: F821
    transaction: Mapped["Transaction"] = relationship("Transaction")  # noqa: F821
