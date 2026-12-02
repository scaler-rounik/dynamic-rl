"""Schemas for the Expense Transactions page."""

from pydantic import BaseModel


class ExpenseTransactionItem(BaseModel):
    """Single row in the expense transactions table."""

    id: int
    txn_date: str
    txn_type: str
    txn_number: str | None = None
    payee_name: str | None = None
    vendor_id: int | None = None
    category: str | None = None
    total: float
    status: str | None = None
    memo: str | None = None
    delivery_method: str | None = None
    due_date: str | None = None
    balance_due: float = 0.0
    class_name: str | None = None
    location: str | None = None

    model_config = {"from_attributes": True}


class ExpenseTransactionListResponse(BaseModel):
    """Paginated list response."""

    transactions: list[ExpenseTransactionItem]
    total: int
    page: int
    page_size: int
    total_pages: int
    total_amount: float
    total_balance: float


class UpdateExpenseTransactionRequest(BaseModel):
    """Partial update for an expense transaction."""

    category: str | None = None
    status: str | None = None
    delivery_method: str | None = None


class TransactionActionResponse(BaseModel):
    """Response for delete/void actions."""

    success: bool
    id: int
