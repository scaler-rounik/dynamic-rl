"""TimeActivity model for tracking employee/vendor time entries."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class TimeActivity(Base):
    """Represents a single day time activity entry."""

    __tablename__ = "time_activities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id"), nullable=False
    )

    # Who performed the work — either an employee or a vendor
    name_type: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # "Employee" or "Vendor"
    employee_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("employees.id"), nullable=True
    )
    vendor_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("vendors.id"), nullable=True
    )

    customer_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id"), nullable=True
    )
    service_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("items.id"), nullable=True
    )

    # Billable
    billable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    hourly_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    taxable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Date & time
    start_date: Mapped[str] = mapped_column(String(20), nullable=False)
    use_start_end_time: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    duration: Mapped[str | None] = mapped_column(
        String(10), nullable=True
    )  # hh:mm format
    start_time: Mapped[str | None] = mapped_column(String(20), nullable=True)
    end_time: Mapped[str | None] = mapped_column(String(20), nullable=True)
    break_duration: Mapped[str | None] = mapped_column(
        String(10), nullable=True
    )  # hh:mm format

    notes: Mapped[str | None] = mapped_column(String(2000), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    company: Mapped["Company"] = relationship("Company")  # noqa: F821
    employee: Mapped["Employee | None"] = relationship("Employee")  # noqa: F821
    vendor: Mapped["Vendor | None"] = relationship("Vendor")  # noqa: F821
    customer: Mapped["Customer | None"] = relationship("Customer")  # noqa: F821
    service: Mapped["Item | None"] = relationship("Item")  # noqa: F821
