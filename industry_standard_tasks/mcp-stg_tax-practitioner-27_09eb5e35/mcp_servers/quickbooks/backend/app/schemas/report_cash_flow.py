"""Pydantic schemas for the Statement of Cash Flows."""

from pydantic import BaseModel


class CashFlowLine(BaseModel):
    """One line of a cash-flow section."""

    label: str
    #: None on heading lines, which show no figure.
    amount: float | None = None
    #: 0 for section-level lines, 1 for the accounts under an adjustments block.
    depth: int = 0
    #: Subtotal lines are shown bold with a rule above, as in QBO.
    is_total: bool = False
    account_id: int | None = None


class CashFlowSection(BaseModel):
    """An activity section with its own net total."""

    name: str
    lines: list[CashFlowLine]
    total_label: str
    total: float


class CashFlowReport(BaseModel):
    """Cash movement over a period, by the indirect method."""

    title: str
    company_name: str
    period_label: str
    from_date: str
    to_date: str
    report_period: str
    accounting_method: str
    sections: list[CashFlowSection]
    net_change: float
    cash_beginning: float
    cash_end: float
    #: False when the sections don't reconcile to the change in cash.
    reconciled: bool
