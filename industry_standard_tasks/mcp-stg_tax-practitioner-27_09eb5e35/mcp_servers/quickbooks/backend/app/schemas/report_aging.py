"""Pydantic schemas for the receivables/payables (aging & balance) reports."""

from pydantic import BaseModel


class AgingSummaryNode(BaseModel):
    """A customer or vendor row in an aging summary, with its sub-customers."""

    id: int
    name: str
    #: Amounts owed by this name alone, one per bucket in report order.
    buckets: list[float] = []
    #: `buckets` plus every descendant's `bucket_totals`, per bucket.
    bucket_totals: list[float] = []
    #: Sum of `buckets`.
    subtotal: float = 0.0
    #: Sum of `bucket_totals`.
    total: float = 0.0
    children: list["AgingSummaryNode"] = []


class AgingSummaryReport(BaseModel):
    """Response schema for the A/R and A/P aging summary reports."""

    title: str
    company_name: str
    #: Human-readable "as of" line, e.g. "As of July 30, 2026".
    period_label: str
    report_period: str
    as_of: str
    #: Column heading for the first column, "Customer" or "Vendor".
    name_label: str
    #: Aging column headings in order; the trailing Total column is implicit.
    bucket_labels: list[str] = []
    rows: list[AgingSummaryNode] = []
    #: Column totals, one per bucket in report order.
    totals: list[float] = []
    total: float = 0.0


class AgingDetailRow(BaseModel):
    """A single open transaction in an aging detail report."""

    id: int
    txn_date: str
    txn_type: str
    txn_number: str | None = None
    #: Customer (A/R) or vendor (A/P) the transaction belongs to.
    name: str | None = None
    due_date: str | None = None
    #: Days past `due_date` as of the report date; negative when not yet due.
    past_due: int = 0
    amount: float = 0.0
    open_balance: float = 0.0


class AgingDetailGroup(BaseModel):
    """One aging bucket and the transactions that fall into it."""

    label: str
    rows: list[AgingDetailRow] = []
    total: float = 0.0


class AgingDetailReport(BaseModel):
    """Response schema for the A/R and A/P aging detail reports."""

    title: str
    company_name: str
    period_label: str
    report_period: str
    as_of: str
    #: Column heading for the name column, "Customer" or "Vendor".
    name_label: str
    groups: list[AgingDetailGroup] = []
    total: float = 0.0


class BalanceSummaryNode(BaseModel):
    """A customer or vendor and its open balance, with sub-customers nested."""

    id: int
    name: str
    #: This name's own open balance.
    subtotal: float = 0.0
    #: `subtotal` plus every sub-customer's total.
    total: float = 0.0
    children: list["BalanceSummaryNode"] = []


class BalanceSummaryReport(BaseModel):
    """Response schema for the Customer/Vendor Balance Summary reports."""

    title: str
    company_name: str
    period_label: str
    report_period: str
    as_of: str
    name_label: str
    rows: list[BalanceSummaryNode] = []
    total: float = 0.0


class BalanceDetailRow(BaseModel):
    """A single open transaction under a customer or vendor."""

    id: int
    txn_date: str
    txn_type: str
    txn_number: str | None = None
    due_date: str | None = None
    #: Days past `due_date` as of the report date; negative when not yet due.
    past_due: int = 0
    amount: float = 0.0
    open_balance: float = 0.0


class BalanceDetailGroup(BaseModel):
    """A customer (or sub-customer) or vendor and the rows filed under it."""

    id: int
    name: str
    #: Contact phone, shown by the Collections report. Blank when unknown.
    phone: str | None = None
    #: Rows for this name plus every sub-customer.
    count: int = 0
    rows: list[BalanceDetailRow] = []
    children: list["BalanceDetailGroup"] = []
    #: This name's own rows.
    subtotal: float = 0.0
    #: `subtotal` plus every sub-customer's total.
    total: float = 0.0


class BalanceDetailReport(BaseModel):
    """Response schema shared by the balance-detail style reports."""

    title: str
    company_name: str
    period_label: str
    report_period: str
    as_of: str
    name_label: str
    groups: list[BalanceDetailGroup] = []
    total: float = 0.0
