"""Appointment model."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Appointment(Base):
    """Represents a scheduled appointment."""

    __tablename__ = "appointments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, ForeignKey("companies.id"), nullable=False)
    customer_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("customers.id"), nullable=True)

    # Customer contact info (may differ from customer record)
    first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Scheduling
    appointment_date: Mapped[str] = mapped_column(String(20), nullable=False)  # YYYY-MM-DD
    start_time: Mapped[str] = mapped_column(String(20), nullable=False)        # e.g. "10:15 AM"
    end_time: Mapped[str] = mapped_column(String(20), nullable=False)          # e.g. "10:45 AM"
    timezone: Mapped[str | None] = mapped_column(String(200), nullable=True)

    # Address
    street_address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    street_address2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Notes
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    company: Mapped["Company"] = relationship("Company")  # noqa: F821
    customer: Mapped["Customer | None"] = relationship("Customer")  # noqa: F821
