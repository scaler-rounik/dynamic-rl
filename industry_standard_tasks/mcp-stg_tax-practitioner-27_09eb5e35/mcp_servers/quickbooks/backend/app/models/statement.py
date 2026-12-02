"""Customer statement model for QuickBooks clone."""

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Statement(Base):
    """A customer statement generated for a date range (FR-036)."""

    __tablename__ = "statements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, ForeignKey("companies.id"), nullable=False)
    customer_id: Mapped[int] = mapped_column(Integer, ForeignKey("customers.id"), nullable=False)

    # "Balance Forward" | "Open Item" | "Transaction Statement"
    statement_type: Mapped[str] = mapped_column(String(40), nullable=False)
    statement_date: Mapped[str] = mapped_column(String(20), nullable=False)
    start_date: Mapped[str] = mapped_column(String(20), nullable=False)
    end_date: Mapped[str] = mapped_column(String(20), nullable=False)

    # Recipient address as sent; may be edited away from the customer's own email.
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    balance: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    # "Saved" once generated, "Sent" when delivered.
    status: Mapped[str] = mapped_column(String(20), default="Saved", nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    customer: Mapped["Customer"] = relationship("Customer")  # noqa: F821
