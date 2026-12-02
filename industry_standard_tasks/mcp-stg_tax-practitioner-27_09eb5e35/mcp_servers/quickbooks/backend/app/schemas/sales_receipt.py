"""Pydantic schemas for SalesReceipt endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SalesReceiptLineCreate(BaseModel):
    line_number: int = 1
    item_id: int | None = None
    item_name: str | None = None
    description: str | None = None
    quantity: float = 0.0
    unit_price: float = 0.0
    amount: float = 0.0
    tax: bool = False


class SalesReceiptLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sales_receipt_id: int
    line_number: int
    item_id: int | None = None
    item_name: str | None = None
    description: str | None = None
    quantity: float
    unit_price: float
    amount: float
    tax: bool


class SalesReceiptCreate(BaseModel):
    # Customer
    customer_id: int | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    send_later: bool = False
    bill_to: str | None = None

    # Receipt details
    receipt_number: str | None = None
    receipt_date: str
    location_of_sale: str | None = None
    status: str = "Saved"

    # Payment
    payment_method_id: int | None = None
    payment_method_name: str | None = None
    deposit_to_account_id: int | None = None
    deposit_to_account_name: str | None = None
    reference_no: str | None = None

    # Financials
    subtotal: float = 0.0
    discount_value: float = 0.0
    discount_type: str = "percent"
    discount_after_tax: bool = False
    tax_rate_name: str | None = None
    tax_rate_percent: float = 0.0
    tax_amount: float = 0.0
    total: float = 0.0
    amount_received: float = 0.0
    balance_due: float = 0.0

    # Messages
    message_on_receipt: str | None = None
    message_on_statement: str | None = None

    lines: list[SalesReceiptLineCreate] = []


class SalesReceiptUpdate(BaseModel):
    customer_id: int | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    send_later: bool | None = None
    bill_to: str | None = None
    receipt_number: str | None = None
    receipt_date: str | None = None
    location_of_sale: str | None = None
    status: str | None = None
    payment_method_id: int | None = None
    payment_method_name: str | None = None
    deposit_to_account_id: int | None = None
    deposit_to_account_name: str | None = None
    reference_no: str | None = None
    subtotal: float | None = None
    discount_value: float | None = None
    discount_type: str | None = None
    discount_after_tax: bool | None = None
    tax_rate_name: str | None = None
    tax_rate_percent: float | None = None
    tax_amount: float | None = None
    total: float | None = None
    amount_received: float | None = None
    balance_due: float | None = None
    message_on_receipt: str | None = None
    message_on_statement: str | None = None
    lines: list[SalesReceiptLineCreate] | None = None


class SalesReceiptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    transaction_id: int | None = None
    customer_id: int | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    send_later: bool
    bill_to: str | None = None
    receipt_number: str | None = None
    receipt_date: str
    location_of_sale: str | None = None
    status: str
    payment_method_id: int | None = None
    payment_method_name: str | None = None
    deposit_to_account_id: int | None = None
    deposit_to_account_name: str | None = None
    reference_no: str | None = None
    subtotal: float
    discount_value: float
    discount_type: str
    discount_after_tax: bool
    tax_rate_name: str | None = None
    tax_rate_percent: float
    tax_amount: float
    total: float
    amount_received: float
    balance_due: float
    message_on_receipt: str | None = None
    message_on_statement: str | None = None
    created_at: datetime
    updated_at: datetime
    lines: list[SalesReceiptLineResponse] = []


class SalesReceiptList(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sales_receipts: list[SalesReceiptResponse]
    total: int
