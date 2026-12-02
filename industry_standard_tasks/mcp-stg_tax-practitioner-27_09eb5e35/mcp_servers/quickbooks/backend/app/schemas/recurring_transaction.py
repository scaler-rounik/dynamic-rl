"""Pydantic schemas for recurring transactions."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class RecurringTransactionCreate(BaseModel):
    template_name: str
    type: str = "Scheduled"
    txn_type: str = "Bill"
    interval: str = "Every Month"
    previous_date: str | None = None
    next_date: str | None = None
    customer_vendor: str | None = None
    amount: float = 0.0
    customer_vendor_id: int | None = None
    terms: str | None = None
    memo: str | None = None
    mailing_address: str | None = None
    category: str | None = None
    description: str | None = None
    doc_number: str | None = None
    due_date: str | None = None
    bank_account: str | None = None
    lines_json: str | None = None


class RecurringTransactionResponse(BaseModel):
    id: int
    company_id: int
    template_name: str
    type: str
    txn_type: str
    interval: str
    previous_date: str | None
    next_date: str | None
    customer_vendor: str | None
    amount: float
    customer_vendor_id: int | None = None
    terms: str | None = None
    memo: str | None = None
    mailing_address: str | None = None
    category: str | None = None
    description: str | None = None
    doc_number: str | None = None
    due_date: str | None = None
    bank_account: str | None = None
    lines_json: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}


class RecurringTransactionList(BaseModel):
    recurring_transactions: list[RecurringTransactionResponse]
    total: int


class ReminderResponse(BaseModel):
    """A single row of the Reminders List (a `Reminder` recurring template)."""

    id: int
    template_name: str
    txn_type: str
    interval: str
    txn_date: str | None
    amount: float
    customer_vendor: str | None


class ReminderList(BaseModel):
    reminders: list[ReminderResponse]
    total: int


class ReminderBatchRequest(BaseModel):
    ids: list[int]
    action: Literal["create", "skip"]


class ReminderBatchFailure(BaseModel):
    id: int
    detail: str


class ReminderBatchResponse(BaseModel):
    success: bool
    action: Literal["create", "skip"]
    processed: list[int]
    failed: list[ReminderBatchFailure]
    created_transaction_ids: list[int]


class ReminderCreateTransactionResponse(BaseModel):
    success: bool
    transaction_id: int
    recurring_transaction: RecurringTransactionResponse
