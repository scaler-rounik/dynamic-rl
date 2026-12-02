"""Pydantic schemas for late fee settings."""

from pydantic import BaseModel, ConfigDict


class LateFeeSettingResponse(BaseModel):
    """Response schema for late fee settings."""

    model_config = ConfigDict(from_attributes=True)

    enabled: bool
    type: str
    amount: float
    rate: float
    frequency: str
    grace_period: str
    apply_sales_tax: bool
    apply_upfront_flat_fee: bool


class LateFeeSettingSave(BaseModel):
    """Request schema for saving late fee settings."""

    enabled: bool = False
    type: str = "flat"
    amount: float = 0.0
    rate: float = 0.0
    frequency: str = "Once per invoice"
    grace_period: str = "None"
    apply_sales_tax: bool = False
    apply_upfront_flat_fee: bool = False
