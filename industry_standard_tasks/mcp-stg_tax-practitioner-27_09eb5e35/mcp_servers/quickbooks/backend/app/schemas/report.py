"""Pydantic schemas for Report endpoints."""

from pydantic import BaseModel, ConfigDict


class AccountListReportRow(BaseModel):
    """A single row in the Account List report."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    account_type: str
    detail_type: str | None = None
    description: str | None = None
    balance: float = 0.0


class AccountListReport(BaseModel):
    """Response schema for the Account List report."""

    title: str = "Account List"
    company_name: str
    rows: list[AccountListReportRow]
    total_balance: float


class PnlColumn(BaseModel):
    """One data column of the report, e.g. a customer or a week."""

    key: str
    label: str


class PnlAccountNode(BaseModel):
    """An account row in the Profit and Loss report, with its subaccounts."""

    id: int
    name: str
    #: Amount posted directly to this account, per column key.
    amounts: dict[str, float] = {}
    #: `amounts` plus every descendant's totals, per column key.
    totals: dict[str, float] = {}
    children: list["PnlAccountNode"] = []


class PnlSection(BaseModel):
    """A top-level P&L section such as Income or Expenses."""

    name: str
    rows: list[PnlAccountNode] = []
    totals: dict[str, float] = {}


class ProfitAndLossReport(BaseModel):
    """Response schema for the Profit and Loss report."""

    title: str = "Profit and Loss"
    company_name: str
    #: Human-readable period, e.g. "June 2026".
    period_label: str
    from_date: str
    to_date: str
    report_period: str
    accounting_method: str
    display_columns_by: str
    #: Data columns in display order; the trailing Total column is implicit.
    columns: list[PnlColumn] = []
    income: PnlSection
    cost_of_goods_sold: PnlSection
    gross_profit: dict[str, float] = {}
    expenses: PnlSection
    net_operating_income: dict[str, float] = {}
    other_income: PnlSection
    other_expenses: PnlSection
    net_other_income: dict[str, float] = {}
    net_income: dict[str, float] = {}


class QuickReportTransaction(BaseModel):
    """A single transaction row in the Account QuickReport."""

    id: int
    distribution_account: str | None = None
    txn_date: str
    txn_type: str
    txn_number: str | None = None
    name: str | None = None
    description: str | None = None
    account_name: str | None = None
    cleared: str | None = None
    amount: float = 0.0
    #: Running balance after this transaction, within its group.
    balance: float = 0.0


class QuickReportGroup(BaseModel):
    """A hierarchical group in the Account QuickReport."""

    name: str
    count: int
    #: Balance carried into the group before any listed transaction.
    beginning_balance: float = 0.0
    transactions: list[QuickReportTransaction] = []
    children: list["QuickReportGroup"] = []
    total: float = 0.0


class AccountQuickReport(BaseModel):
    """Response schema for the Account QuickReport."""

    title: str = "Account QuickReport"
    company_name: str
    account_name: str
    account_id: int
    #: Human-readable start of the report window, e.g. "April 30, 2026".
    since_date: str
    #: ISO bounds of the window, for the "From"/"To" inputs. None means open-ended.
    from_date: str | None = None
    to_date: str | None = None
    report_period: str = "Since 90 days ago"
    groups: list[QuickReportGroup]
    total: float


class OpenInvoiceRow(BaseModel):
    """A single open invoice in the Open Invoices report."""

    id: int
    txn_date: str
    txn_type: str
    txn_number: str | None = None
    term: str | None = None
    due_date: str | None = None
    open_balance: float = 0.0


class TransactionListRow(BaseModel):
    """A single transaction in the Transaction List by Customer report."""

    id: int
    txn_date: str
    txn_type: str
    txn_number: str | None = None
    #: "Yes" when the transaction posts to the ledger, else "No".
    posting: str = "Yes"
    memo: str | None = None
    account_full_name: str | None = None
    amount: float = 0.0


class TimeActivityRow(BaseModel):
    """A single time entry in the time-tracking reports."""

    id: int
    txn_date: str
    #: The service item the time was booked against, as its full
    #: "Category:Item" name.
    activity: str | None = None
    #: Employee or vendor who did the work.
    employee: str | None = None
    memo: str | None = None
    #: As entered, in hh:mm.
    duration: str | None = None
    billable: bool = False
    rate: float | None = None
    amount: float = 0.0


class CustomerGroup(BaseModel):
    """A customer (or sub-customer) and the rows filed under it."""

    id: int
    name: str
    #: Rows for this customer plus every sub-customer.
    count: int = 0
    open_invoice_rows: list[OpenInvoiceRow] = []
    transaction_rows: list[TransactionListRow] = []
    time_rows: list[TimeActivityRow] = []
    children: list["CustomerGroup"] = []
    #: This customer's own rows.
    subtotal: float = 0.0
    #: `subtotal` plus every sub-customer's total.
    total: float = 0.0


class CustomerReport(BaseModel):
    """Response schema shared by the customer-grouped reports."""

    title: str
    company_name: str
    period_label: str
    report_period: str
    from_date: str | None = None
    to_date: str | None = None
    as_of: str | None = None
    groups: list[CustomerGroup] = []
    total: float = 0.0
