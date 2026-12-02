"""Pydantic schemas for the Balance Sheet family and the P&L variants.

The Balance Sheet, its Summary and its Comparison are the same tree rendered at
different depths and over different column sets, so they share one response
model. The P&L variants (Comparison, % of income, YTD comparison) reuse the
existing `PnlSection` tree with a report-specific column list.
"""

from typing import Literal

from pydantic import BaseModel

from app.schemas.report import PnlSection

#: How the client should render a column's values.
ColumnFormat = Literal["amount", "percent"]

#: Where a node sits in the Balance Sheet outline. Only `account` rows come from
#: the chart of accounts; the rest are fixed report scaffolding.
NodeLevel = Literal["section", "group", "account"]


class ReportColumn(BaseModel):
    """One data column, e.g. the as-of date or a "% change" column."""

    key: str
    label: str
    format: ColumnFormat = "amount"


class BalanceNode(BaseModel):
    """A row in the Balance Sheet outline: a section, a group or an account."""

    #: Stable identity for React keys; unique within a report.
    key: str
    name: str
    level: NodeLevel
    #: Posted directly to this node, per column key. Empty for scaffolding rows.
    amounts: dict[str, float] = {}
    #: `amounts` plus every descendant's totals, per column key.
    totals: dict[str, float] = {}
    children: list["BalanceNode"] = []
    #: Label of the subtotal line closing this node, e.g. "Total Bank Accounts".
    #: None when the node renders without one (leaf accounts).
    total_label: str | None = None


class BalanceSheetReport(BaseModel):
    """Response schema for Balance Sheet, Summary and Comparison."""

    title: str = "Balance Sheet"
    company_name: str
    #: Human-readable as-of line, e.g. "As of July 30, 2026".
    period_label: str
    as_of: str
    report_period: str
    accounting_method: str
    columns: list[ReportColumn] = []
    assets: BalanceNode
    liabilities_and_equity: BalanceNode
    #: True when Total Assets equals Total Liabilities and Equity in every column.
    balanced: bool = True
    #: Total Assets minus Total Liabilities and Equity, per column key.
    out_of_balance: dict[str, float] = {}


class DetailTransaction(BaseModel):
    """One transaction line under an account in a Detail report."""

    id: int
    txn_date: str
    txn_type: str
    txn_number: str | None = None
    name: str | None = None
    memo: str | None = None
    #: The other side of the entry, as recorded on the register row.
    split: str | None = None
    #: Balance Sheet Detail only: the positive side of `amount`, when it is one.
    debit: float | None = None
    #: Balance Sheet Detail only: the negative side of `amount`, when it is one.
    credit: float | None = None
    #: Profit and Loss Detail only: from the parent transaction.
    location: str | None = None
    #: Profit and Loss Detail only: from the parent transaction.
    class_name: str | None = None
    amount: float = 0.0
    #: Running balance within the account, after this line.
    balance: float = 0.0


class DetailAccount(BaseModel):
    """An account and the transactions filed under it during the period."""

    id: int
    name: str
    #: Balance carried into the period. Always 0.00 for income and expenses.
    beginning_balance: float = 0.0
    transactions: list[DetailTransaction] = []
    #: Sum of `transactions`.
    total: float = 0.0
    #: `beginning_balance` + `total`.
    ending_balance: float = 0.0


class DetailGroup(BaseModel):
    """A report section, e.g. "Bank Accounts" or "Income"."""

    name: str
    accounts: list[DetailAccount] = []
    total: float = 0.0


class DetailReport(BaseModel):
    """Response schema for Balance Sheet Detail and Profit and Loss Detail."""

    title: str
    company_name: str
    period_label: str
    from_date: str
    to_date: str
    report_period: str
    accounting_method: str
    groups: list[DetailGroup] = []
    #: Grand total across every group. Net Income for the P&L Detail.
    total: float = 0.0
    total_label: str = "TOTAL"


class PnlVariantReport(BaseModel):
    """A Profit and Loss rendered over a report-specific column set."""

    title: str
    company_name: str
    period_label: str
    from_date: str
    to_date: str
    report_period: str
    accounting_method: str
    columns: list[ReportColumn] = []
    income: PnlSection
    cost_of_goods_sold: PnlSection
    gross_profit: dict[str, float] = {}
    expenses: PnlSection
    net_operating_income: dict[str, float] = {}
    other_income: PnlSection
    other_expenses: PnlSection
    net_other_income: dict[str, float] = {}
    net_income: dict[str, float] = {}
