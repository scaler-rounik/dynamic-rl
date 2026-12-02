"""Pydantic schemas for Dashboard endpoint."""

from pydantic import BaseModel


class BankAccountSummary(BaseModel):
    """A bank/credit-card account summary for the dashboard."""

    id: int
    name: str
    account_type: str
    balance: float
    bank_balance: float
    posted_balance: float
    transaction_count: int
    last_updated_minutes: int
    comment_count: int


class ProfitAndLossSummary(BaseModel):
    """Profit & loss overview."""

    income: float
    expenses: float
    net_income: float


class ProfitAndLossPeriodSummary(ProfitAndLossSummary):
    """Profit & loss for a window, plus the comparable earlier window.

    The dashboard widget renders the trend line ("Up 12% from prior month")
    from `prior_net_income`, so both windows come back in one round trip.
    """

    from_date: str
    to_date: str
    prior_income: float
    prior_expenses: float
    prior_net_income: float


class TransactionSummary(BaseModel):
    """Minimal transaction info for recent list."""

    id: int
    txn_type: str
    date: str
    total: float
    status: str


class DashboardResponse(BaseModel):
    """Top-level dashboard payload matching frontend DashboardData."""

    total_income: float
    total_expenses: float
    net_income: float
    payments_this_week_amount: float
    payments_this_week_count: int
    net_income_last_month: float
    open_invoices: int
    overdue_invoices: int
    open_invoices_amount: float
    overdue_invoices_amount: float
    recent_transactions: list[TransactionSummary]
    bank_accounts: list[BankAccountSummary]
    profit_and_loss: ProfitAndLossSummary
