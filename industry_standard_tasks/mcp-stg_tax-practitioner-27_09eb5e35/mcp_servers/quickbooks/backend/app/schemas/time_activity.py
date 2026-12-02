"""Schemas for time activity endpoints."""

from pydantic import BaseModel


class TimeActivityCreate(BaseModel):
    """Request body for creating a time activity."""

    name_type: str  # "Employee" or "Vendor"
    employee_id: int | None = None
    vendor_id: int | None = None
    customer_id: int | None = None
    service_id: int | None = None
    billable: bool = False
    hourly_rate: float | None = None
    taxable: bool = False
    start_date: str
    use_start_end_time: bool = False
    duration: str | None = None
    start_time: str | None = None
    end_time: str | None = None
    break_duration: str | None = None
    notes: str | None = None


class TimeActivityResponse(BaseModel):
    """Response for a single time activity."""

    id: int
    name_type: str
    employee_id: int | None = None
    vendor_id: int | None = None
    employee_name: str | None = None
    vendor_name: str | None = None
    customer_id: int | None = None
    customer_name: str | None = None
    service_id: int | None = None
    service_name: str | None = None
    billable: bool = False
    hourly_rate: float | None = None
    taxable: bool = False
    start_date: str
    use_start_end_time: bool = False
    duration: str | None = None
    start_time: str | None = None
    end_time: str | None = None
    break_duration: str | None = None
    notes: str | None = None
    created_at: str | None = None
    updated_at: str | None = None

    model_config = {"from_attributes": True}


class TimeActivityListResponse(BaseModel):
    """Paginated list response."""

    time_activities: list[TimeActivityResponse]
    total: int
