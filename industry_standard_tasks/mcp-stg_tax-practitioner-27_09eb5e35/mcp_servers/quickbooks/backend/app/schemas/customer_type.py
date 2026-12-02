"""Pydantic schemas for customer types."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CustomerTypeCreate(BaseModel):
    """Request body for creating a customer type."""

    name: str


class CustomerTypeResponse(BaseModel):
    """Response schema for a single customer type."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    created_at: datetime | None = None
    updated_at: datetime | None = None


class CustomerTypeList(BaseModel):
    """Response schema for listing customer types."""

    customer_types: list[CustomerTypeResponse]
    total: int
