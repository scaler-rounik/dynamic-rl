"""Pydantic schemas for appointments."""

from pydantic import BaseModel


class AppointmentCreate(BaseModel):
    customer_id: int | None = None
    first_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    appointment_date: str          # YYYY-MM-DD
    start_time: str                # e.g. "10:15 AM"
    end_time: str | None = None    # e.g. "10:45 AM" — computed if omitted
    timezone: str | None = None
    street_address: str | None = None
    street_address2: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    description: str | None = None


class AppointmentResponse(BaseModel):
    id: int
    customer_id: int | None
    customer_name: str | None
    first_name: str | None
    last_name: str | None
    email: str | None
    appointment_date: str
    start_time: str
    end_time: str
    timezone: str | None
    street_address: str | None
    street_address2: str | None
    city: str | None
    state: str | None
    postal_code: str | None
    description: str | None
    created_at: str | None
    updated_at: str | None


class AppointmentListResponse(BaseModel):
    appointments: list[AppointmentResponse]
    total: int
