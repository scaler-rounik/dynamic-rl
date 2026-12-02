"""Pydantic schemas for invoice column labels."""

from pydantic import BaseModel, ConfigDict


class InvoiceColumnLabelResponse(BaseModel):
    """Response schema for invoice column labels."""

    model_config = ConfigDict(from_attributes=True)

    service_date: str
    product_service: str
    sku: str
    description: str
    qty: str
    rate: str
    amount: str


class InvoiceColumnLabelUpdate(BaseModel):
    """Request schema for updating invoice column labels."""

    service_date: str | None = None
    product_service: str | None = None
    sku: str | None = None
    description: str | None = None
    qty: str | None = None
    rate: str | None = None
    amount: str | None = None
