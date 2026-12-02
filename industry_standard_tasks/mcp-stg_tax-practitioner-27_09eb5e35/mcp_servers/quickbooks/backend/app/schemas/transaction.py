"""Pydantic schemas for Transaction endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class TransactionLineCreate(BaseModel):
    """Request body for a transaction line item."""

    line_number: int = 1
    item_id: int | None = None
    description: str | None = None
    quantity: float | None = None
    unit_price: float | None = None
    amount: float = 0.0
    account_id: int | None = None
    category: str | None = None
    billable: bool = False
    tax: bool = False
    customer_id: int | None = None
    customer_name: str | None = None


class TransactionLineResponse(BaseModel):
    """Response schema for a transaction line item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    transaction_id: int
    line_number: int
    item_id: int | None = None
    item_name: str | None = None
    description: str | None = None
    quantity: float | None = None
    unit_price: float | None = None
    amount: float
    account_id: int | None = None
    category: str | None = None
    billable: bool = False
    tax: bool = False
    customer_id: int | None = None
    customer_name: str | None = None


class TransactionCreate(BaseModel):
    """Request body for creating a transaction."""

    txn_type: str
    txn_number: str | None = None
    txn_date: str
    due_date: str | None = None
    customer_id: int | None = None
    vendor_id: int | None = None
    account_id: int | None = None
    subtotal: float = 0.0
    tax_amount: float = 0.0
    total: float = 0.0
    balance_due: float = 0.0
    status: str | None = None
    memo: str | None = None
    category: str | None = None
    payee_name: str | None = None
    payment_method_id: int | None = None
    delivery_method: str | None = None
    lines: list[TransactionLineCreate] = []


class TransactionResponse(BaseModel):
    """Response schema for a single transaction."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    txn_type: str
    txn_number: str | None = None
    txn_date: str
    due_date: str | None = None
    customer_id: int | None = None
    vendor_id: int | None = None
    account_id: int | None = None
    subtotal: float
    tax_amount: float
    total: float
    balance_due: float
    status: str | None = None
    fulfillment_status: str | None = None
    memo: str | None = None
    category: str | None = None
    payee_name: str | None = None
    payment_method_id: int | None = None
    delivery_method: str | None = None
    customer_name: str | None = None
    vendor_name: str | None = None
    lines: list[TransactionLineResponse] = []
    created_at: datetime | None = None
    updated_at: datetime | None = None


class TransactionUpdate(BaseModel):
    """Request body for updating a transaction (partial, supports line replacement)."""

    txn_number: str | None = None
    txn_date: str | None = None
    due_date: str | None = None
    customer_id: int | None = None
    subtotal: float | None = None
    tax_amount: float | None = None
    total: float | None = None
    balance_due: float | None = None
    status: str | None = None
    memo: str | None = None
    delivery_method: str | None = None
    payment_method_id: int | None = None
    lines: list[TransactionLineCreate] | None = None


class TransactionList(BaseModel):
    """Response schema for listing transactions."""

    transactions: list[TransactionResponse]
    total: int
