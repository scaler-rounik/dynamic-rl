"""Statement of Cash Flows, by the indirect method.

Cash is explained by starting from net income and adjusting for the period's
movement in every non-cash Balance Sheet account: a bigger asset consumed cash,
a bigger liability or equity balance provided it. Both inputs come from the
services behind the P&L and the Balance Sheet, so this report ties to them.
"""

from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models.account import Account
from app.schemas.report_cash_flow import CashFlowLine, CashFlowReport, CashFlowSection
from app.services.balance_sheet import (
    BANK,
    CREDIT_CARD,
    EQUITY,
    FIXED_ASSETS,
    LONG_TERM_LIABILITIES,
    OTHER_ASSETS,
    OTHER_CURRENT_ASSETS,
    OTHER_CURRENT_LIABILITIES,
    PAYABLE,
    RECEIVABLE,
    balance_sheet_accounts,
    balances_as_of,
)
from app.services.profit_and_loss import net_income as ledger_net_income

OPERATING = "OPERATING ACTIVITIES"
INVESTING = "INVESTING ACTIVITIES"
FINANCING = "FINANCING ACTIVITIES"

#: Which activity section an account type's movement belongs to.
SECTION_BY_TYPE: dict[str, str] = {
    RECEIVABLE: OPERATING,
    OTHER_CURRENT_ASSETS: OPERATING,
    PAYABLE: OPERATING,
    CREDIT_CARD: OPERATING,
    OTHER_CURRENT_LIABILITIES: OPERATING,
    FIXED_ASSETS: INVESTING,
    OTHER_ASSETS: INVESTING,
    LONG_TERM_LIABILITIES: FINANCING,
    EQUITY: FINANCING,
}

#: Asset types, where a rising balance is a use of cash.
ASSET_TYPES = frozenset(
    {RECEIVABLE, OTHER_CURRENT_ASSETS, FIXED_ASSETS, OTHER_ASSETS}
)

SECTION_TOTALS = {
    OPERATING: "Net cash provided by operating activities",
    INVESTING: "Net cash provided by investing activities",
    FINANCING: "Net cash provided by financing activities",
}


def _day_before(iso: str) -> str:
    return (date.fromisoformat(iso) - timedelta(days=1)).isoformat()


def _account_label(account: Account) -> str:
    return account.display_name or account.name


def build_report(
    db: Session,
    company_id: int,
    company_name: str,
    from_date: str,
    to_date: str,
    report_period: str,
    accounting_method: str,
    period_label: str,
) -> CashFlowReport:
    """Operating, investing and financing cash flows for the period."""
    opening_cutoff = _day_before(from_date)
    # Same basis as the net income below: a cash-basis report that explained
    # cash-basis income with accrual-basis balance movements would not tie.
    opening = balances_as_of(db, company_id, opening_cutoff, accounting_method)
    closing = balances_as_of(db, company_id, to_date, accounting_method)

    accounts = balance_sheet_accounts(db, company_id)
    net_income = ledger_net_income(
        db, company_id, from_date, to_date, accounting_method
    )

    cash_beginning = 0.0
    cash_end = 0.0
    moves: dict[str, list[CashFlowLine]] = {
        OPERATING: [],
        INVESTING: [],
        FINANCING: [],
    }

    for account in sorted(accounts, key=_account_label):
        start = opening.get(account.id, 0.0)
        end = closing.get(account.id, 0.0)
        if account.account_type == BANK:
            cash_beginning += start
            cash_end += end
            continue

        section = SECTION_BY_TYPE.get(account.account_type)
        if section is None:
            continue

        delta = round(end - start, 2)
        if delta == 0:
            continue

        # A growing asset absorbs cash; a growing liability or equity supplies it.
        effect = -delta if account.account_type in ASSET_TYPES else delta
        moves[section].append(
            CashFlowLine(
                label=_account_label(account),
                amount=round(effect, 2),
                depth=1,
                account_id=account.id,
            )
        )

    sections: list[CashFlowSection] = []

    adjustments = moves[OPERATING]
    operating_lines: list[CashFlowLine] = [
        CashFlowLine(label="Net Income", amount=net_income)
    ]
    if adjustments:
        operating_lines.append(
            CashFlowLine(
                label=(
                    "Adjustments to reconcile Net Income to Net Cash provided by "
                    "operations:"
                )
            )
        )
        operating_lines.extend(adjustments)
        operating_lines.append(
            CashFlowLine(
                label=(
                    "Total Adjustments to reconcile Net Income to Net Cash provided "
                    "by operations:"
                ),
                amount=round(sum(line.amount or 0.0 for line in adjustments), 2),
                is_total=True,
            )
        )
    operating_total = round(
        net_income + sum(line.amount or 0.0 for line in adjustments), 2
    )
    sections.append(
        CashFlowSection(
            name=OPERATING,
            lines=operating_lines,
            total_label=SECTION_TOTALS[OPERATING],
            total=operating_total,
        )
    )

    for name in (INVESTING, FINANCING):
        lines = [CashFlowLine(**line.model_dump()) for line in moves[name]]
        for line in lines:
            line.depth = 0
        sections.append(
            CashFlowSection(
                name=name,
                lines=lines,
                total_label=SECTION_TOTALS[name],
                total=round(sum(line.amount or 0.0 for line in lines), 2),
            )
        )

    net_change = round(sum(section.total for section in sections), 2)
    cash_beginning = round(cash_beginning, 2)
    cash_end = round(cash_end, 2)

    return CashFlowReport(
        title="Statement of Cash Flows",
        company_name=company_name,
        period_label=period_label,
        from_date=from_date,
        to_date=to_date,
        report_period=report_period,
        accounting_method=accounting_method,
        sections=sections,
        net_change=net_change,
        cash_beginning=cash_beginning,
        cash_end=cash_end,
        reconciled=round(cash_beginning + net_change - cash_end, 2) == 0,
    )
