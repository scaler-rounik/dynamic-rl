"""Pydantic schemas for Company endpoints."""

from pydantic import BaseModel, ConfigDict


class CompanyResponse(BaseModel):
    """Response schema for company info."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    legal_name: str | None = None
    email: str | None = None
    phone: str | None = None
    website: str | None = None
    receipt_email_prefix: str | None = None
    receipt_email_allow_everyone: bool | None = None
    receipt_blocked_senders: list[str] | None = None
    address_line1: str | None = None
    address_line2: str | None = None
    city: str | None = None
    state: str | None = None
    zip_code: str | None = None
    country: str | None = None
    public_address_line: str | None = None
    public_city: str | None = None
    public_state: str | None = None
    public_zip_code: str | None = None


class CompanyUpdate(BaseModel):
    """Request body for updating company info (partial)."""

    name: str | None = None
    email: str | None = None
    phone: str | None = None
    website: str | None = None
    receipt_email_prefix: str | None = None
    receipt_email_allow_everyone: bool | None = None
    receipt_blocked_senders: list[str] | None = None
    address_line1: str | None = None
    address_line2: str | None = None
    city: str | None = None
    state: str | None = None
    zip_code: str | None = None
    country: str | None = None
    public_address_line: str | None = None
    public_city: str | None = None
    public_state: str | None = None
    public_zip_code: str | None = None
