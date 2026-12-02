"""Pydantic schemas for payment method endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PaymentMethodCreate(BaseModel):
    """Request body for creating a payment method."""

    name: str
    is_credit_card: bool = False


class PaymentMethodResponse(BaseModel):
    """Response schema for a payment method."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    name: str
    is_credit_card: bool
    is_active: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


class PaymentMethodList(BaseModel):
    """Response schema for listing payment methods."""

    payment_methods: list[PaymentMethodResponse]
    total: int
