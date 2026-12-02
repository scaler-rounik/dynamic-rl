"""Schemas for bank routing number lookup."""

from pydantic import BaseModel


class BankRoutingNumberResponse(BaseModel):
    """Response for a routing number lookup."""

    routing_number: str
    bank_name: str
    city: str | None = None
    state: str | None = None
    is_valid: bool = True

    model_config = {"from_attributes": True}


class BankRoutingValidation(BaseModel):
    """Validation-only response."""

    routing_number: str
    is_valid: bool
    bank_name: str | None = None
