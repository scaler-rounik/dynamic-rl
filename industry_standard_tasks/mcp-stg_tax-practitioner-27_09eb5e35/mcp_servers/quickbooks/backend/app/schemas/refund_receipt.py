"""Pydantic schemas for Refund Receipt endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class RefundReceiptLineCreate(BaseModel):
    """Request body for a refund receipt line item."""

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


class RefundReceiptLineResponse(BaseModel):
    """Response schema for a refund receipt line item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    refund_receipt_id: int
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


class RefundReceiptCreate(BaseModel):
    """Request body for creating a refund receipt."""

    # Customer
    customer_id: int | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    bill_to: str | None = None

    # Refund receipt details
    refund_receipt_number: str | None = None
    refund_receipt_date: str
    location_of_sale: str | None = None
    status: str = "Saved"

    # Payment / Refund method
    payment_method_id: int | None = None
    payment_method_name: str | None = None
    refund_from_account_id: int | None = None
    refund_from_account_name: str | None = None
    check_no: str | None = None
    print_later: bool = False

    # Financials
    subtotal: float = 0.0
    discount_value: float = 0.0
    discount_type: str = "percent"
    discount_after_tax: bool = False
    tax_rate_name: str | None = None
    tax_rate_percent: float = 0.0
    tax_amount: float = 0.0
    tax_amount_manual: float | None = None
    total: float = 0.0
    balance_due: float = 0.0

    # Notes
    note_to_customer: str | None = None
    memo_on_statement: str | None = None

    # Lines
    lines: list[RefundReceiptLineCreate] = []


class RefundReceiptResponse(BaseModel):
    """Response schema for a refund receipt."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    transaction_id: int | None = None

    # Customer
    customer_id: int | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    bill_to: str | None = None

    # Refund receipt details
    refund_receipt_number: str | None = None
    refund_receipt_date: str
    location_of_sale: str | None = None
    status: str

    # Payment / Refund method
    payment_method_id: int | None = None
    payment_method_name: str | None = None
    refund_from_account_id: int | None = None
    refund_from_account_name: str | None = None
    check_no: str | None = None
    print_later: bool = False

    # Financials
    subtotal: float
    discount_value: float
    discount_type: str
    discount_after_tax: bool = False
    tax_rate_name: str | None = None
    tax_rate_percent: float
    tax_amount: float
    tax_amount_manual: float | None = None
    total: float
    balance_due: float

    # Notes
    note_to_customer: str | None = None
    memo_on_statement: str | None = None

    # Lines
    lines: list[RefundReceiptLineResponse] = []

    # Timestamps
    created_at: datetime | None = None
    updated_at: datetime | None = None


class RefundReceiptUpdate(BaseModel):
    """Request body for updating a refund receipt (partial)."""

    customer_id: int | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    bill_to: str | None = None

    refund_receipt_number: str | None = None
    refund_receipt_date: str | None = None
    location_of_sale: str | None = None
    status: str | None = None

    payment_method_id: int | None = None
    payment_method_name: str | None = None
    refund_from_account_id: int | None = None
    refund_from_account_name: str | None = None
    check_no: str | None = None
    print_later: bool | None = None

    subtotal: float | None = None
    discount_value: float | None = None
    discount_type: str | None = None
    discount_after_tax: bool | None = None
    tax_rate_name: str | None = None
    tax_rate_percent: float | None = None
    tax_amount: float | None = None
    tax_amount_manual: float | None = None
    total: float | None = None
    balance_due: float | None = None

    note_to_customer: str | None = None
    memo_on_statement: str | None = None

    lines: list[RefundReceiptLineCreate] | None = None


class RefundReceiptList(BaseModel):
    """Response schema for listing refund receipts."""

    refund_receipts: list[RefundReceiptResponse]
    total: int


class NextRefundReceiptNumberResponse(BaseModel):
    """Response schema for the next available refund receipt number."""

    next_number: str
