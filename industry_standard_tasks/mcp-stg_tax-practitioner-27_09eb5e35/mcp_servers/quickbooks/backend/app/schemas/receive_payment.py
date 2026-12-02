"""Pydantic schemas for Receive Payment endpoint."""

from pydantic import BaseModel


class InvoicePaymentItem(BaseModel):
    invoice_id: int
    amount: float


class InvoicePaymentDetail(BaseModel):
    """Rich invoice payment info returned in ReceivePaymentResponse."""
    invoice_id: int
    amount: float
    invoice_number: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    original_amount: float | None = None
    open_balance: float | None = None


class CreditApplicationItem(BaseModel):
    credit_memo_id: int
    amount: float


class ReceivePaymentCreate(BaseModel):
    customer_id: int | None = None
    payment_date: str
    payment_method_id: int | None = None
    deposit_to_account_id: int | None = None
    reference_no: str | None = None
    amount_received: float
    memo: str | None = None
    invoice_payments: list[InvoicePaymentItem] = []
    credit_applications: list[CreditApplicationItem] = []
    source_txn_id: int | None = None


class CreditApplicationDetail(BaseModel):
    """Info about a credit memo applied in this payment."""
    credit_memo_id: int
    credit_memo_txn_id: int | None = None
    amount: float


class ReceivePaymentResponse(BaseModel):
    id: int
    customer_id: int | None
    payment_date: str
    payment_method_id: int | None
    deposit_to_account_id: int | None
    reference_no: str | None
    amount_received: float
    memo: str | None
    status: str | None = None
    invoice_payments: list[InvoicePaymentDetail]
    credit_applications: list[CreditApplicationDetail] = []
