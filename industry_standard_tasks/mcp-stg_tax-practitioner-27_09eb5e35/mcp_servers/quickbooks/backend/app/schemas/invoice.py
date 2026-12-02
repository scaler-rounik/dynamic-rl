"""Pydantic schemas for Invoice endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class InvoiceLineCreate(BaseModel):
    """Request body for an invoice line item."""

    line_number: int = 1
    line_type: str = "item"
    item_id: int | None = None
    item_name: str | None = None
    sku: str | None = None
    service_date: str | None = None
    description: str | None = None
    quantity: float = 0.0
    unit_price: float = 0.0
    amount: float = 0.0
    text: str | None = None
    tax: bool = False


class InvoiceLineResponse(BaseModel):
    """Response schema for an invoice line item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_id: int
    line_number: int
    line_type: str
    item_id: int | None = None
    item_name: str | None = None
    sku: str | None = None
    service_date: str | None = None
    description: str | None = None
    quantity: float
    unit_price: float
    amount: float
    text: str | None = None
    tax: bool = False


class InvoiceAttachmentCreate(BaseModel):
    """Request body for a file attached to an invoice (served path + metadata)."""

    name: str
    url: str
    size: int = 0
    attach_to_email: bool = True


class InvoiceAttachmentResponse(BaseModel):
    """Response schema for an invoice attachment."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_id: int
    name: str
    url: str
    size: int
    attach_to_email: bool = True


class InvoiceCreate(BaseModel):
    """Request body for creating an invoice."""

    # Customer
    customer_id: int | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    bill_to: str | None = None
    ship_to: str | None = None
    ship_via: str | None = None
    shipping_date: str | None = None
    tracking_no: str | None = None

    # Invoice details
    invoice_number: str | None = None
    terms: str | None = None
    invoice_date: str
    due_date: str
    status: str = "Draft"

    # Financials
    subtotal: float = 0.0
    discount_value: float = 0.0
    discount_type: str = "percent"
    tax_rate_name: str | None = None
    tax_rate_percent: float = 0.0
    tax_amount: float = 0.0
    tax_manual_override: bool = False
    tax_manual_rate: float = 0.0
    tax_manual_amount: float = 0.0
    tax_manual_reason: str | None = None
    shipping_amount: float = 0.0
    total: float = 0.0
    deposit_amount: float = 0.0
    deposit_payment_method: str | None = None
    deposit_reference_no: str | None = None
    deposit_to_account_id: int | None = None
    deposit_to_account_name: str | None = None
    balance_due: float = 0.0

    # Payment
    payment_instructions: str | None = None

    # Notes
    note_to_customer: str | None = None
    internal_notes: str | None = None
    memo_on_statement: str | None = None

    # Lines
    lines: list[InvoiceLineCreate] = []
    attachments: list[InvoiceAttachmentCreate] = []

    # Source transactions (Estimates / Delayed Charges / Delayed Credits) to mark as Converted
    source_txn_ids: list[int] = []


class InvoiceResponse(BaseModel):
    """Response schema for an invoice."""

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

    # Invoice details
    invoice_number: str | None = None
    terms: str | None = None
    invoice_date: str
    due_date: str
    status: str

    # Financials
    subtotal: float
    discount_value: float
    discount_type: str
    tax_rate_name: str | None = None
    tax_rate_percent: float
    tax_amount: float
    tax_manual_override: bool
    tax_manual_rate: float
    tax_manual_amount: float
    tax_manual_reason: str | None = None
    shipping_amount: float
    total: float
    deposit_amount: float
    deposit_payment_method: str | None = None
    deposit_reference_no: str | None = None
    deposit_to_account_id: int | None = None
    deposit_to_account_name: str | None = None
    balance_due: float

    # Payment
    payment_instructions: str | None = None

    # Notes
    note_to_customer: str | None = None
    internal_notes: str | None = None
    memo_on_statement: str | None = None

    # Lines
    lines: list[InvoiceLineResponse] = []
    attachments: list[InvoiceAttachmentResponse] = []

    # Timestamps
    created_at: datetime | None = None
    updated_at: datetime | None = None


class FindInvoiceResponse(BaseModel):
    """Lightweight response for find-by-number — works for both invoices and transactions."""

    id: int
    invoice_number: str | None = None
    customer_id: int | None = None
    customer_name: str | None = None
    invoice_date: str
    due_date: str
    total: float
    balance_due: float
    status: str


class InvoiceUpdate(BaseModel):
    """Request body for updating an invoice (partial)."""

    customer_id: int | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    bill_to: str | None = None
    ship_to: str | None = None
    ship_via: str | None = None
    shipping_date: str | None = None
    tracking_no: str | None = None

    invoice_number: str | None = None
    terms: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    status: str | None = None

    subtotal: float | None = None
    discount_value: float | None = None
    discount_type: str | None = None
    tax_rate_name: str | None = None
    tax_rate_percent: float | None = None
    tax_amount: float | None = None
    tax_manual_override: bool | None = None
    tax_manual_rate: float | None = None
    tax_manual_amount: float | None = None
    tax_manual_reason: str | None = None
    shipping_amount: float | None = None
    total: float | None = None
    deposit_amount: float | None = None
    deposit_payment_method: str | None = None
    deposit_reference_no: str | None = None
    deposit_to_account_id: int | None = None
    deposit_to_account_name: str | None = None
    balance_due: float | None = None

    payment_instructions: str | None = None

    note_to_customer: str | None = None
    internal_notes: str | None = None
    memo_on_statement: str | None = None

    lines: list[InvoiceLineCreate] | None = None
    attachments: list[InvoiceAttachmentCreate] | None = None


class InvoiceList(BaseModel):
    """Response schema for listing invoices."""

    invoices: list[InvoiceResponse]
    total: int


class InvoicesMoneyBarSummary(BaseModel):
    """Summary data for the invoices money bar."""

    unpaid_total: float = 0.0
    overdue_amount: float = 0.0
    not_due_amount: float = 0.0
    paid_total: float = 0.0
    not_deposited_amount: float = 0.0
    deposited_amount: float = 0.0


class NextInvoiceNumberResponse(BaseModel):
    """Response schema for the next available invoice number."""

    next_number: str
