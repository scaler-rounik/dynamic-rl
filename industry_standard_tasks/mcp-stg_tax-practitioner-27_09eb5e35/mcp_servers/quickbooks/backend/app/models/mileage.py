"""Mileage tracking models — vehicles and trips (FR-050)."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Vehicle(Base):
    """A vehicle trips can be logged against."""

    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    year: Mapped[str | None] = mapped_column(String(10), nullable=True)
    make: Mapped[str | None] = mapped_column(String(100), nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # "Car" | "Van" | "Truck" | "Motorcycle"
    vehicle_type: Mapped[str] = mapped_column(String(30), default="Car", nullable=False)
    # "Owned" | "Leased"
    ownership: Mapped[str] = mapped_column(String(20), default="Owned", nullable=False)
    #: Exactly one vehicle per company is the primary, shown with a PRIMARY badge.
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    #: YYYY-MM-DD; when the vehicle was bought / placed in service.
    purchase_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    service_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    #: Tax year the vehicle details apply to.
    tax_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    trips: Mapped[list["MileageEntry"]] = relationship(
        "MileageEntry", back_populates="vehicle"
    )


class MileageEntry(Base):
    """A single logged trip.

    Column set mirrors `mileage_entries` in database_schema.sql.
    """

    __tablename__ = "mileage_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id"), nullable=False
    )
    employee_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("employees.id"), nullable=True
    )
    # Stored as YYYY-MM-DD, matching the transaction tables.
    trip_date: Mapped[str] = mapped_column(String(20), nullable=False)
    distance: Mapped[float] = mapped_column(Float, nullable=False)
    rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    # "business" | "personal" | "medical" | "charity"
    purpose: Mapped[str] = mapped_column(String(20), default="business", nullable=False)
    from_location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    to_location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    vehicle_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("vehicles.id"), nullable=True
    )
    is_round_trip: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # "automatic" | "reviewed" | "dismissed"
    status: Mapped[str] = mapped_column(String(20), default="reviewed", nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    vehicle: Mapped["Vehicle | None"] = relationship("Vehicle", back_populates="trips")
