"""Pydantic schemas for the Reconciliation Report."""

from pydantic import BaseModel


class ReconReportRow(BaseModel):
    """One cleared or uncleared transaction line."""

    date: str
    txn_type: str
    ref_no: str | None = None
    account: str | None = None
    payee: str | None = None
    amount: float
    transaction_id: int | None = None


class ReconReportSection(BaseModel):
    """A titled block of lines with its own total."""

    title: str
    rows: list[ReconReportRow]
    total: float


class ReconciliationReport(BaseModel):
    """The report QBO produces once an account has been reconciled."""

    company_name: str
    account_id: int
    account_name: str
    #: True for credit-card style registers, where the section wording differs.
    credit_register: bool
    statement_date: str
    reconciled_on: str | None = None
    reconciled_by: str | None = None

    # Summary block
    beginning_balance: float
    payments_cleared_count: int
    payments_cleared_total: float
    deposits_cleared_count: int
    deposits_cleared_total: float
    ending_balance: float
    uncleared_as_of: float
    register_balance_as_of: float
    cleared_after: float
    uncleared_after: float
    register_balance_today: float
    #: Date the two "after the statement date" figures are carried up to.
    today: str

    # Detail blocks
    details: list[ReconReportSection]
    additional: list[ReconReportSection]


class ReconciliationReportList(BaseModel):
    """Completed reconciliations available as reports, newest first."""

    items: list["ReconciliationReportListItem"]


class ReconciliationReportListItem(BaseModel):
    """One row of the Reconciliation Reports index."""

    reconciliation_id: int
    account_id: int
    account_name: str
    statement_date: str
    reconciled_on: str | None = None
    ending_balance: float


ReconciliationReportList.model_rebuild()
