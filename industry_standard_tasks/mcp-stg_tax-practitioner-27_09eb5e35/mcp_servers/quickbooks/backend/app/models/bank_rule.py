"""BankRule model for automatic bank transaction categorization."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class BankRule(Base):
    """A rule that automatically categorizes bank transactions."""

    __tablename__ = "bank_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    money_direction: Mapped[str] = mapped_column(
        String(20), nullable=False, default="money_out"
    )
    account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=True
    )
    match_logic: Mapped[str] = mapped_column(
        String(10), nullable=False, default="all"
    )
    conditions: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    transaction_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    category: Mapped[str | None] = mapped_column(String(255), nullable=True)
    category_account_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payee_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    payee_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    product_service: Mapped[str | None] = mapped_column(String(255), nullable=True)
    customer_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id"), nullable=True
    )
    split_by: Mapped[str | None] = mapped_column(String(20), nullable=True)
    split_lines: Mapped[str | None] = mapped_column(Text, nullable=True)
    action_mode: Mapped[str] = mapped_column(
        String(10), nullable=False, default="assign"
    )
    auto_add: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )
