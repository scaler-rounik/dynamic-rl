"""Contractor model for QuickBooks clone."""

from datetime import datetime

from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Contractor(Base):
    """Represents a contractor."""

    __tablename__ = "contractors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id"), nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contractor_type: Mapped[str | None] = mapped_column(
        String(50), nullable=True, default="Individual"
    )
    ssn: Mapped[str | None] = mapped_column(String(20), nullable=True)
    address_line1: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address_city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    address_state: Mapped[str | None] = mapped_column(String(50), nullable=True)
    address_zip: Mapped[str | None] = mapped_column(String(20), nullable=True)
    status: Mapped[str | None] = mapped_column(String(50), nullable=True, default="active")
    w9_status: Mapped[str | None] = mapped_column(
        String(50), nullable=True, default="missing"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    company: Mapped["Company"] = relationship(  # noqa: F821
        "Company", back_populates="contractors"
    )
    payments: Mapped[list["ContractorPayment"]] = relationship(  # noqa: F821
        "ContractorPayment", back_populates="contractor", cascade="all, delete-orphan"
    )


class ContractorPayment(Base):
    """Represents a payment made to a contractor."""

    __tablename__ = "contractor_payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    contractor_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("contractors.id"), nullable=False
    )
    pay_date: Mapped[str] = mapped_column(String(20), nullable=False)
    payment_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    pay_method: Mapped[str | None] = mapped_column(String(50), nullable=True)
    pay_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    # Relationships
    contractor: Mapped["Contractor"] = relationship(
        "Contractor", back_populates="payments"
    )
