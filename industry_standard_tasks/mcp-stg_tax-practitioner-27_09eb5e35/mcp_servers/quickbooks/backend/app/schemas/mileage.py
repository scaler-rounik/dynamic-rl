"""Pydantic schemas for mileage tracking."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

TripPurpose = Literal["business", "personal", "medical", "charity"]
TripStatus = Literal["automatic", "reviewed", "dismissed"]


VehicleType = Literal["Car", "Van", "Truck", "Motorcycle"]


class VehicleCreate(BaseModel):
    name: str
    year: str | None = None
    make: str | None = None
    model: str | None = None
    vehicle_type: VehicleType = "Car"
    ownership: Literal["Owned", "Leased"] = "Owned"
    is_primary: bool = False
    purchase_date: str | None = None
    service_date: str | None = None
    tax_year: int | None = None
    is_active: bool = True


class VehicleUpdate(BaseModel):
    name: str | None = None
    year: str | None = None
    make: str | None = None
    model: str | None = None
    vehicle_type: VehicleType | None = None
    ownership: Literal["Owned", "Leased"] | None = None
    is_primary: bool | None = None
    purchase_date: str | None = None
    service_date: str | None = None
    tax_year: int | None = None
    is_active: bool | None = None


class VehicleResponse(BaseModel):
    id: int
    company_id: int
    name: str
    year: str | None
    make: str | None
    model: str | None
    vehicle_type: str
    ownership: str
    is_primary: bool
    purchase_date: str | None
    service_date: str | None
    tax_year: int | None
    is_active: bool
    #: Business miles logged against this vehicle in the current tax year.
    business_miles: float = 0.0
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}


class VehicleList(BaseModel):
    vehicles: list[VehicleResponse]
    total: int


class MileageEntryCreate(BaseModel):
    trip_date: str
    distance: float
    purpose: TripPurpose = "business"
    from_location: str | None = None
    to_location: str | None = None
    description: str | None = None
    vehicle_id: int | None = None
    employee_id: int | None = None
    is_round_trip: bool = False
    status: TripStatus = "reviewed"
    #: Omit to apply the company's standard rate for the trip year.
    rate: float | None = None


class MileageEntryUpdate(BaseModel):
    trip_date: str | None = None
    distance: float | None = None
    purpose: TripPurpose | None = None
    from_location: str | None = None
    to_location: str | None = None
    description: str | None = None
    vehicle_id: int | None = None
    employee_id: int | None = None
    is_round_trip: bool | None = None
    status: TripStatus | None = None
    rate: float | None = None


class MileageEntryResponse(BaseModel):
    id: int
    company_id: int
    employee_id: int | None
    trip_date: str
    distance: float
    rate: float | None
    amount: float | None
    purpose: str
    from_location: str | None
    to_location: str | None
    description: str | None
    vehicle_id: int | None
    vehicle_name: str | None = None
    is_round_trip: bool
    status: str
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}


class MileageSummary(BaseModel):
    """Totals for the overview card. Scoped to a tax year, not the active tab."""

    tax_year: int
    total_miles: float
    business_miles: float
    personal_miles: float
    potential_deduction: float
    trip_count: int
    #: Deduction and count for trips still awaiting review.
    unreviewed_count: int
    unreviewed_deduction: float
    #: Drives the "N Business trips in <month>" caption.
    business_trips_this_month: int
    current_month_name: str
    rate_per_mile: float


class MileageEntryList(BaseModel):
    mileage_entries: list[MileageEntryResponse]
    total: int


class TaxYearList(BaseModel):
    tax_years: list[int]
