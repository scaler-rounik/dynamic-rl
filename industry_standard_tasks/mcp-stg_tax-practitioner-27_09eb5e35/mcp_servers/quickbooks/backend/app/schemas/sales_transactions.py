"""Pydantic schemas for Sales Transactions endpoints."""

from pydantic import BaseModel, ConfigDict


class SalesTransactionItem(BaseModel):
    """Single sales transaction row for the list view."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    txn_date: str
    txn_type: str
    txn_number: str | None = None
    customer_id: int | None = None
    customer_name: str | None = None
    memo: str | None = None
    total: float
    status: str | None = None
    delivery_method: str | None = None
    due_date: str | None = None
    balance: float | None = None
    email: str | None = None
    aging: int | None = None
    last_delivered: str | None = None
    attachments: int = 0
    total_before_tax: float | None = None
    tax_amount: float | None = None


class SalesTransactionSummary(BaseModel):
    """Summary stats shown at the top of the Sales Transactions page."""

    estimates_amount: float
    estimates_count: int
    unbilled_income_amount: float
    overdue_invoices_amount: float
    overdue_invoices_count: int
    open_invoices_amount: float
    open_invoices_count: int
    recently_paid_amount: float
    recently_paid_count: int


class SalesTransactionListResponse(BaseModel):
    """Paginated list of sales transactions."""

    transactions: list[SalesTransactionItem]
    total: int
    page: int
    page_size: int
    total_pages: int
    total_amount: float


class UpdateTransactionRequest(BaseModel):
    """Request body for updating a transaction."""

    status: str | None = None
    delivery_method: str | None = None
    fulfillment_status: str | None = None


class SendTransactionRequest(BaseModel):
    """Request body for sending a transaction via email."""

    to: str
    cc: str | None = None
    bcc: str | None = None
    subject: str | None = None
    email_body: str | None = None
    send_me_copy: bool = False
    save_email: bool = False


class LinkedPaymentInfo(BaseModel):
    """Info about a payment transaction linked to an invoice."""

    id: int
    txn_number: str | None = None
    txn_date: str
    total: float
    delivery_method: str | None = None


class LinkedInvoiceInfo(BaseModel):
    """Info about the invoice a transaction was converted into."""

    id: int
    txn_number: str | None = None


class TransactionLineDetail(BaseModel):
    """A single line item within a transaction detail view."""

    id: int
    item_id: int | None = None
    item_name: str | None = None
    description: str | None = None
    quantity: float | None = None
    unit_price: float | None = None
    amount: float
    tax: bool = False


class SalesTransactionDetail(BaseModel):
    """Full detail of a single sales transaction for the drawer view."""

    id: int
    txn_type: str
    txn_number: str | None = None
    txn_date: str
    due_date: str | None = None
    customer_id: int | None = None
    status: str | None = None
    memo: str | None = None
    total: float
    balance_due: float | None = None
    delivery_method: str | None = None
    sent_date: str | None = None
    sent_to: str | None = None
    sent_cc: str | None = None
    sent_bcc: str | None = None
    customer_name: str | None = None
    customer_first_name: str | None = None
    customer_company_name: str | None = None
    customer_email: str | None = None
    customer_phone: str | None = None
    customer_mobile: str | None = None
    customer_fax: str | None = None
    customer_website: str | None = None
    customer_billing_address: str | None = None
    discount_value: float | None = None
    discount_type: str | None = None
    payment_method_name: str | None = None
    lines: list[TransactionLineDetail] = []
    linked_payments: list[LinkedPaymentInfo] = []
    linked_invoice: LinkedInvoiceInfo | None = None
