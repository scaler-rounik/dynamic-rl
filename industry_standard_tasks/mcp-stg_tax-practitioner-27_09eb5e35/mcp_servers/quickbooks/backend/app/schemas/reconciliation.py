"""Pydantic schemas for Reconciliation endpoints."""

from pydantic import BaseModel, ConfigDict


class ReconcileSetupResponse(BaseModel):
    """Data needed for the reconcile setup page."""

    account_id: int
    account_name: str
    account_type: str
    beginning_balance: float  # From last completed reconciliation or 0


class ReconcileStartRequest(BaseModel):
    """Request to start reconciliation."""

    account_id: int
    statement_date: str  # yyyy-mm-dd
    statement_balance: float
    # Optional charge fields
    service_charge_date: str | None = None
    service_charge_amount: float = 0
    service_charge_account_id: int | None = None
    interest_earned_date: str | None = None
    interest_earned_amount: float = 0
    interest_earned_account_id: int | None = None
    finance_charge_date: str | None = None
    finance_charge_amount: float = 0
    finance_charge_account_id: int | None = None


class ReconcileStartResponse(BaseModel):
    """Response after starting reconciliation."""

    reconciliation_id: int
    account_id: int


class ReconcileTransactionItem(BaseModel):
    """A single transaction in the reconcile view."""

    id: int  # register_transaction_id
    #: Linked source transaction, used to open its edit page.
    transaction_id: int | None = None
    txn_date: str
    txn_type: str
    ref_no: str | None = None
    account: str | None = None
    payee: str | None = None
    memo: str | None = None
    charge: float | None = None  # payment amount
    payment_amount: float | None = None  # deposit amount
    is_cleared: bool = False


class ReconcileAccountResponse(BaseModel):
    """Full reconcile account page data."""

    model_config = ConfigDict(from_attributes=True)

    reconciliation_id: int
    account_id: int
    account_name: str
    account_type: str
    statement_date: str
    statement_balance: float
    beginning_balance: float
    cleared_balance: float
    difference: float
    charges_count: int
    charges_total: float
    payments_count: int
    payments_total: float
    transactions: list[ReconcileTransactionItem]
    # Charge/interest fields for Edit Info drawer
    service_charge_date: str | None = None
    service_charge_amount: float = 0
    service_charge_account_id: int | None = None
    service_charge_account_name: str | None = None
    interest_earned_date: str | None = None
    interest_earned_amount: float = 0
    interest_earned_account_id: int | None = None
    interest_earned_account_name: str | None = None
    finance_charge_date: str | None = None
    finance_charge_amount: float = 0
    finance_charge_account_id: int | None = None
    finance_charge_account_name: str | None = None


class ReconcileToggleRequest(BaseModel):
    """Toggle cleared status for transactions."""

    register_transaction_ids: list[int]
    is_cleared: bool


class ReconcileEditInfoRequest(BaseModel):
    """Request to update reconciliation info."""

    statement_balance: float
    statement_date: str
    service_charge_date: str | None = None
    service_charge_amount: float = 0
    service_charge_account_id: int | None = None
    interest_earned_date: str | None = None
    interest_earned_amount: float = 0
    interest_earned_account_id: int | None = None
    finance_charge_date: str | None = None
    finance_charge_amount: float = 0
    finance_charge_account_id: int | None = None


class ReconcileSaveResponse(BaseModel):
    """Response for save/finish."""

    status: str
    message: str


class ReconcileHistoryItem(BaseModel):
    """A single completed reconciliation in history view."""

    id: int
    statement_date: str
    completed_date: str | None = None
    ending_balance: float
    changes: float = 0.0
    auto_adjustment: float = 0.0
    has_statement: bool = True


class ReconcileHistoryResponse(BaseModel):
    """Response for reconciliation history by account."""

    account_id: int
    account_name: str
    items: list[ReconcileHistoryItem]


class ReconcileSummaryRow(BaseModel):
    """One account's most recent completed reconciliation."""

    account_id: int
    account_name: str
    account_type: str
    statement_date: str
    reconciled_on: str | None


class ReconcileSummaryResponse(BaseModel):
    company_name: str
    rows: list[ReconcileSummaryRow]
