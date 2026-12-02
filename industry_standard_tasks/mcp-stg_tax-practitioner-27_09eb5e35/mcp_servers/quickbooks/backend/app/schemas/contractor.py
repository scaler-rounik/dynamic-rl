"""Pydantic schemas for Contractor endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ContractorCreate(BaseModel):
    """Schema for creating a new contractor."""

    display_name: str
    first_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    contractor_type: str | None = "Individual"
    ssn: str | None = None
    address_line1: str | None = None
    address_city: str | None = None
    address_state: str | None = None
    address_zip: str | None = None
    status: str | None = "active"
    w9_status: str | None = "missing"


class ContractorUpdate(BaseModel):
    """Schema for partially updating a contractor."""

    display_name: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    contractor_type: str | None = None
    ssn: str | None = None
    address_line1: str | None = None
    address_city: str | None = None
    address_state: str | None = None
    address_zip: str | None = None
    status: str | None = None
    w9_status: str | None = None


class ContractorResponse(BaseModel):
    """Response schema for a single contractor."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    display_name: str
    first_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    contractor_type: str | None = None
    ssn: str | None = None
    address_line1: str | None = None
    address_city: str | None = None
    address_state: str | None = None
    address_zip: str | None = None
    status: str | None = None
    w9_status: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ContractorList(BaseModel):
    """Response schema for listing contractors."""

    contractors: list[ContractorResponse]
    total: int


class ContractorPaymentResponse(BaseModel):
    """Response schema for a contractor payment."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    contractor_id: int
    pay_date: str
    payment_type: str | None = None
    pay_method: str | None = None
    pay_status: str | None = None
    category: str | None = None
    amount: float
    created_at: datetime | None = None


class ContractorPaymentCreate(BaseModel):
    """Schema for creating a contractor payment."""

    pay_date: str
    payment_type: str | None = None
    pay_method: str | None = None
    pay_status: str | None = None
    category: str | None = None
    amount: float = 0.0


class ContractorPaymentList(BaseModel):
    """Response schema for listing contractor payments."""

    payments: list[ContractorPaymentResponse]
    total: int
    total_amount: float
