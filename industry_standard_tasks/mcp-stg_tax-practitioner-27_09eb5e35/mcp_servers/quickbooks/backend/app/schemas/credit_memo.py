"""Pydantic schemas for Credit Memo endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CreditMemoLineCreate(BaseModel):
    """Request body for a credit memo line item."""

    line_number: int = 1
    line_type: str = "item"
    item_id: int | None = None
    item_name: str | None = None
    sku: str | None = None
    description: str | None = None
    quantity: float = 0.0
    unit_price: float = 0.0
    amount: float = 0.0
    tax: bool = False


class CreditMemoLineResponse(BaseModel):
    """Response schema for a credit memo line item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    credit_memo_id: int
    line_number: int
    line_type: str
    item_id: int | None = None
    item_name: str | None = None
    sku: str | None = None
    description: str | None = None
    quantity: float
    unit_price: float
    amount: float
    tax: bool = False


class CreditMemoCreate(BaseModel):
    """Request body for creating a credit memo."""

    # Customer
    customer_id: int | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    bill_to: str | None = None

    # Credit memo details
    credit_memo_number: str | None = None
    credit_memo_date: str
    status: str = "Unapplied"

    # Financials
    subtotal: float = 0.0
    discount_value: float = 0.0
    discount_type: str = "percent"
    tax_rate_name: str | None = None
    tax_rate_percent: float = 0.0
    tax_amount: float = 0.0
    shipping_amount: float = 0.0
    total: float = 0.0
    balance_due: float = 0.0

    # Location
    location_of_sale: str | None = None

    # Notes
    note_to_customer: str | None = None
    memo_on_statement: str | None = None

    # Lines
    lines: list[CreditMemoLineCreate] = []


class CreditMemoResponse(BaseModel):
    """Response schema for a credit memo."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    transaction_id: int | None = None

    # Customer
    customer_id: int | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    bill_to: str | None = None

    # Credit memo details
    credit_memo_number: str | None = None
    credit_memo_date: str
    status: str

    # Financials
    subtotal: float
    discount_value: float
    discount_type: str
    tax_rate_name: str | None = None
    tax_rate_percent: float
    tax_amount: float
    shipping_amount: float = 0.0
    total: float
    balance_due: float

    # Location
    location_of_sale: str | None = None

    # Notes
    note_to_customer: str | None = None
    memo_on_statement: str | None = None

    # Lines
    lines: list[CreditMemoLineResponse] = []

    # Timestamps
    created_at: datetime | None = None
    updated_at: datetime | None = None


class CreditMemoUpdate(BaseModel):
    """Request body for updating a credit memo (partial)."""

    customer_id: int | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    bill_to: str | None = None

    credit_memo_number: str | None = None
    credit_memo_date: str | None = None
    status: str | None = None

    subtotal: float | None = None
    discount_value: float | None = None
    discount_type: str | None = None
    tax_rate_name: str | None = None
    tax_rate_percent: float | None = None
    tax_amount: float | None = None
    shipping_amount: float | None = None
    total: float | None = None
    balance_due: float | None = None

    location_of_sale: str | None = None

    note_to_customer: str | None = None
    memo_on_statement: str | None = None

    lines: list[CreditMemoLineCreate] | None = None


class CreditMemoList(BaseModel):
    """Response schema for listing credit memos."""

    credit_memos: list[CreditMemoResponse]
    total: int


class NextCreditMemoNumberResponse(BaseModel):
    """Response schema for the next available credit memo number."""

    next_number: str


class CreditMemoPaymentInfo(BaseModel):
    """Info about a payment that applied credit from this credit memo."""

    id: int
    txn_number: str | None = None
    txn_date: str
    amount_applied: float
