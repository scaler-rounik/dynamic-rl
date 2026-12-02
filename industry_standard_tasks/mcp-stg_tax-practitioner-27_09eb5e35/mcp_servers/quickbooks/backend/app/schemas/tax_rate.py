"""Pydantic schemas for tax rate endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class TaxRateCreate(BaseModel):
    """Request body for creating a tax rate."""

    name: str
    percent: float


class TaxRateResponse(BaseModel):
    """Response schema for a tax rate."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    percent: float
    created_at: datetime | None = None
    updated_at: datetime | None = None


class TaxRateList(BaseModel):
    """Response schema for listing tax rates."""

    tax_rates: list[TaxRateResponse]
