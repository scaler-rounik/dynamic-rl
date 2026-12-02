"""Pydantic schemas for Estimate endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EstimateLineCreate(BaseModel):
    """Request body for an estimate line item."""

    line_number: int = 1
    line_type: str = "item"
    item_id: int | None = None
    item_name: str | None = None
    sku: str | None = None
    description: str | None = None
    quantity: float = 0.0
    unit_price: float = 0.0
    amount: float = 0.0
    text: str | None = None
    service_date: str | None = None


class EstimateLineResponse(BaseModel):
    """Response schema for an estimate line item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    estimate_id: int
    line_number: int
    line_type: str
    item_id: int | None = None
    item_name: str | None = None
    sku: str | None = None
    description: str | None = None
    quantity: float
    unit_price: float
    amount: float
    text: str | None = None
    service_date: str | None = None


class EstimateCreate(BaseModel):
    """Request body for creating an estimate."""

    # Link to existing transaction (for seeded data)
    transaction_id: int | None = None

    # Customer
    customer_id: int | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    bill_to: str | None = None
    ship_to: str | None = None
    ship_via: str | None = None
    shipping_date: str | None = None
    tracking_no: str | None = None

    # Estimate details
    estimate_number: str | None = None
    terms: str | None = None
    estimate_date: str
    expiration_date: str
    status: str = "Pending"
    accepted_by: str | None = None
    accepted_date: str | None = None

    # Financials
    subtotal: float = 0.0
    discount_value: float = 0.0
    discount_type: str = "percent"
    discount_after_tax: bool = False
    tax_rate_name: str | None = None
    tax_rate_percent: float = 0.0
    tax_amount: float = 0.0
    tax_manual_override: bool = False
    tax_manual_rate: float = 0.0
    tax_manual_amount: float = 0.0
    tax_manual_reason: str | None = None
    shipping_amount: float = 0.0
    total: float = 0.0

    # Notes
    note_to_customer: str | None = None
    internal_notes: str | None = None
    memo_on_statement: str | None = None
    payment_instructions: str | None = None

    # Lines
    lines: list[EstimateLineCreate] = []


class EstimateResponse(BaseModel):
    """Response schema for an estimate."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    transaction_id: int | None = None

    # Customer
    customer_id: int | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    bill_to: str | None = None
    ship_to: str | None = None
    ship_via: str | None = None
    shipping_date: str | None = None
    tracking_no: str | None = None

    # Estimate details
    estimate_number: str | None = None
    terms: str | None = None
    estimate_date: str
    expiration_date: str
    status: str
    accepted_by: str | None = None
    accepted_date: str | None = None

    # Financials
    subtotal: float
    discount_value: float
    discount_type: str
    discount_after_tax: bool
    tax_rate_name: str | None = None
    tax_rate_percent: float
    tax_amount: float
    tax_manual_override: bool
    tax_manual_rate: float
    tax_manual_amount: float
    tax_manual_reason: str | None = None
    shipping_amount: float
    total: float

    # Notes
    note_to_customer: str | None = None
    internal_notes: str | None = None
    memo_on_statement: str | None = None
    payment_instructions: str | None = None

    # Lines
    lines: list[EstimateLineResponse] = []

    # Timestamps
    created_at: datetime | None = None
    updated_at: datetime | None = None


class EstimateUpdate(BaseModel):
    """Request body for updating an estimate (partial)."""

    customer_id: int | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    bill_to: str | None = None
    ship_to: str | None = None
    ship_via: str | None = None
    shipping_date: str | None = None
    tracking_no: str | None = None

    estimate_number: str | None = None
    terms: str | None = None
    estimate_date: str | None = None
    expiration_date: str | None = None
    status: str | None = None
    accepted_by: str | None = None
    accepted_date: str | None = None

    subtotal: float | None = None
    discount_value: float | None = None
    discount_type: str | None = None
    discount_after_tax: bool | None = None
    tax_rate_name: str | None = None
    tax_rate_percent: float | None = None
    tax_amount: float | None = None
    tax_manual_override: bool | None = None
    tax_manual_rate: float | None = None
    tax_manual_amount: float | None = None
    tax_manual_reason: str | None = None
    shipping_amount: float | None = None
    total: float | None = None

    note_to_customer: str | None = None
    internal_notes: str | None = None
    memo_on_statement: str | None = None
    payment_instructions: str | None = None

    lines: list[EstimateLineCreate] | None = None


class EstimateList(BaseModel):
    """Response schema for listing estimates."""

    estimates: list[EstimateResponse]
    total: int
