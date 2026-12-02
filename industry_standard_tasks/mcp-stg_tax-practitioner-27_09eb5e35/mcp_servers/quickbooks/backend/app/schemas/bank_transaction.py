"""Pydantic schemas for BankTransaction endpoints."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class BankTransactionResponse(BaseModel):
    """Response schema for a single bank transaction."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    account_id: int
    txn_date: str
    description: str
    spent: float | None = None
    received: float | None = None
    payee_name: str | None = None
    payee_type: str | None = None
    customer_id: int | None = None
    vendor_id: int | None = None
    category: str | None = None
    category_account_id: int | None = None
    match_status: str = "none"
    match_description: str | None = None
    status: str = "pending"
    action_type: str = "Post"
    has_rule: bool = False
    applied_rule_id: int | None = None
    post_method: str | None = None
    billable_customer_id: int | None = None
    has_attachment: bool = False
    comment_count: int = 0
    memo: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class BankTransactionList(BaseModel):
    """Response schema for listing bank transactions."""

    transactions: list[BankTransactionResponse]
    total: int


class BankTransactionUpdate(BaseModel):
    """Request body for partial update of a bank transaction."""

    status: Literal["pending", "posted", "excluded"] | None = None
    match_status: Literal["none", "suggested", "matched"] | None = None
    match_description: Annotated[str, Field(max_length=500)] | None = None
    category: Annotated[str, Field(max_length=255)] | None = None
    category_account_id: int | None = None
    payee_name: Annotated[str, Field(max_length=255)] | None = None
    payee_type: Literal["customer", "vendor"] | None = None
    customer_id: int | None = None
    vendor_id: int | None = None
    action_type: Literal["Post", "Match"] | None = None
    memo: Annotated[str, Field(max_length=1000)] | None = None
    billable_customer_id: int | None = None


class BatchUpdateRequest(BaseModel):
    """Request body for batch-updating bank transactions."""

    ids: list[int]
    update: BankTransactionUpdate


class BankAccountSummary(BaseModel):
    """Summary of a bank account with transaction counts and balances."""

    id: int
    name: str
    transaction_count: int
    bank_balance: float
    posted_balance: float


class CategorizationHistoryItem(BaseModel):
    """A single category usage entry from past transactions."""

    category: str
    category_account_id: int | None = None
    count: int
    last_used_date: str


class CategorizationHistoryResponse(BaseModel):
    """Response for categorization history lookup."""

    items: list[CategorizationHistoryItem]


class SplitLineCreate(BaseModel):
    """A single split line when posting a split transaction."""

    line_type: Literal["category", "product_service"] = "category"
    category: str | None = None
    category_account_id: int | None = None
    amount: float
    description: str | None = None
    item_id: int | None = None
    item_name: str | None = None
    qty: float | None = None
    rate: float | None = None


class SplitLineResponse(SplitLineCreate):
    """Response for a split line."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    bank_transaction_id: int
    sort_order: int


class SplitRequest(BaseModel):
    """Request to create split lines for a bank transaction."""

    lines: list[SplitLineCreate]
