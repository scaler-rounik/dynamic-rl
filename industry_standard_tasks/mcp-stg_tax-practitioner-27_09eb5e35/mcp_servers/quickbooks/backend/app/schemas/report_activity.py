"""
Schemas for the sales, expense and accountant activity reports.

Every one of these reports is a table of transaction-shaped rows, optionally
nested under a customer / vendor / product / account heading. Rather than a
bespoke row model per report they share one wide row whose unused fields stay
`None`, which keeps the response shape (and the matching frontend renderer)
identical across all twenty-one reports.
"""

from pydantic import BaseModel


class ActivityRow(BaseModel):
    """One line of a report. Only the fields a report declares are populated."""

    #: Stable key for React — unique within a report.
    id: str
    #: Source transaction, when the row came from one.
    txn_id: int | None = None

    txn_date: str | None = None
    txn_type: str | None = None
    txn_number: str | None = None
    due_date: str | None = None
    #: Customer, vendor or payee, depending on the report.
    name: str | None = None
    #: Set instead of `name` where a report shows customer and vendor apart.
    customer: str | None = None
    vendor: str | None = None
    product_service: str | None = None
    memo: str | None = None
    account: str | None = None
    #: The account on the other side of the entry, or the item distribution.
    split: str | None = None
    #: "Yes"/"No" — whether the transaction reaches the ledger.
    posting: str | None = None
    #: "Yes"/"No" — `Vendor.track_1099`.
    track_1099: str | None = None
    #: "R" once the register row is reconciled, otherwise None.
    cleared: str | None = None
    status: str | None = None
    #: Estimate acceptance, from `Estimate.accepted_date` / `.accepted_by`.
    accepted_on: str | None = None
    accepted_by: str | None = None

    quantity: float | None = None
    rate: float | None = None
    amount: float | None = None
    #: Running total within the row's group.
    balance: float | None = None
    open_balance: float | None = None
    debit: float | None = None
    credit: float | None = None
    #: Share of the report total, 0-100.
    percent: float | None = None
    income: float | None = None
    expenses: float | None = None
    net_income: float | None = None
    #: Product profitability. `cogs` is quantity sold x `Item.cost`, and so is
    #: reported for inventory items only — a service item records no cost of
    #: goods. The three derived figures stay None wherever `cogs` does.
    avg_price: float | None = None
    cogs: float | None = None
    avg_cogs: float | None = None
    gross_margin: float | None = None
    gross_margin_percent: float | None = None


class ActivityGroup(BaseModel):
    """A customer / vendor / product / account / transaction heading."""

    id: str
    name: str
    #: Rows in this group and every descendant.
    count: int
    rows: list[ActivityRow] = []
    children: list["ActivityGroup"] = []
    #: Subtotals keyed by row field name, e.g. `{"amount": 1987.5}`.
    totals: dict[str, float] = {}


class ActivityReport(BaseModel):
    """A grouped or flat activity report."""

    title: str
    company_name: str
    period_label: str
    report_period: str
    from_date: str | None = None
    to_date: str | None = None
    #: True when `groups` carries the data, False when `rows` does.
    grouped: bool = False
    rows: list[ActivityRow] = []
    groups: list[ActivityGroup] = []
    #: Report totals keyed by row field name.
    totals: dict[str, float] = {}
