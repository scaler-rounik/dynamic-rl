"""The Reconciliation Report: what a finished reconciliation settled.

Everything is derived from the reconciliation and the register rows it points
at, so the report is a faithful record of that session rather than a fresh
recomputation: re-running it later cannot change what was reconciled.
"""

from datetime import date

from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.company import Company
from app.models.reconciliation import Reconciliation, ReconciliationItem
from app.models.register_transaction import RegisterTransaction
from app.schemas.report_reconciliation import (
    ReconciliationReport,
    ReconReportRow,
    ReconReportSection,
)

#: Registers whose balance grows on the credit side. QBO words their sections in
#: card terms — charges rather than payments.
CREDIT_ACCOUNT_TYPES = frozenset(
    {
        "Credit Card",
        "Accounts payable (A/P)",
        "Other Current Liabilities",
        "Long Term Liabilities",
    }
)


def _net(row: RegisterTransaction) -> float:
    """Signed effect of a register row on the account's balance."""
    return (row.deposit or 0.0) - (row.payment or 0.0)


def _row(reg: RegisterTransaction) -> ReconReportRow:
    return ReconReportRow(
        date=reg.txn_date,
        txn_type=reg.txn_type,
        ref_no=reg.ref_no,
        account=reg.account_name,
        payee=reg.payee,
        amount=round(_net(reg), 2),
        transaction_id=reg.transaction_id,
    )


def _section(title: str, rows: list[RegisterTransaction]) -> ReconReportSection:
    lines = [_row(reg) for reg in sorted(rows, key=lambda r: (r.txn_date, r.id))]
    return ReconReportSection(
        title=title,
        rows=lines,
        total=round(sum(line.amount for line in lines), 2),
    )


def build_report(
    db: Session, company: Company, recon: Reconciliation
) -> ReconciliationReport:
    """Summary and detail blocks for one completed reconciliation."""
    account = db.query(Account).filter(Account.id == recon.account_id).first()
    account_name = (account.display_name or account.name) if account else ""
    credit = bool(account and account.account_type in CREDIT_ACCOUNT_TYPES)

    cleared_ids: set[int] = set()
    cleared: list[RegisterTransaction] = []
    items = (
        db.query(ReconciliationItem)
        .filter(
            ReconciliationItem.reconciliation_id == recon.id,
            ReconciliationItem.is_cleared == 1,
        )
        .all()
    )
    for item in items:
        reg = item.register_transaction
        if reg is not None:
            cleared_ids.add(reg.id)
            cleared.append(reg)

    register = (
        db.query(RegisterTransaction)
        .filter(
            RegisterTransaction.company_id == company.id,
            RegisterTransaction.account_id == recon.account_id,
        )
        .all()
    )

    stmt_date = recon.statement_date
    cleared_through = [r for r in cleared if r.txn_date <= stmt_date]
    cleared_later = [r for r in cleared if r.txn_date > stmt_date]
    uncleared = [r for r in register if r.id not in cleared_ids]
    uncleared_through = [r for r in uncleared if r.txn_date <= stmt_date]
    uncleared_later = [r for r in uncleared if r.txn_date > stmt_date]

    payments = [r for r in cleared_through if (r.payment or 0.0) > 0]
    deposits = [r for r in cleared_through if (r.deposit or 0.0) > 0]

    payments_total = round(sum(_net(r) for r in payments), 2)
    deposits_total = round(sum(_net(r) for r in deposits), 2)
    ending = round(recon.beginning_balance + payments_total + deposits_total, 2)
    uncleared_as_of = round(sum(_net(r) for r in uncleared_through), 2)
    register_as_of = round(ending + uncleared_as_of, 2)
    cleared_after = round(sum(_net(r) for r in cleared_later), 2)
    uncleared_after = round(sum(_net(r) for r in uncleared_later), 2)

    charge_word = "Charges and cash advances" if credit else "Checks and payments"
    credit_word = "Payments and credits" if credit else "Deposits and other credits"

    details = [
        _section(f"{charge_word} cleared ({len(payments)})", payments),
        _section(f"{credit_word} cleared ({len(deposits)})", deposits),
    ]

    unc_payments = [r for r in uncleared_through if (r.payment or 0.0) > 0]
    unc_deposits = [r for r in uncleared_through if (r.deposit or 0.0) > 0]
    stmt = _format_date(stmt_date)
    additional = [
        _section(
            f"Uncleared {charge_word.lower()} as of {stmt} ({len(unc_payments)})",
            unc_payments,
        ),
        _section(
            f"Uncleared {credit_word.lower()} as of {stmt} ({len(unc_deposits)})",
            unc_deposits,
        ),
    ]

    return ReconciliationReport(
        company_name=company.name,
        account_id=recon.account_id,
        account_name=account_name,
        credit_register=credit,
        statement_date=stmt_date,
        reconciled_on=recon.completed_date,
        # The app has no user identity to attribute the session to, so QBO's
        # "Reconciled by" line is left out rather than filled with a guess.
        reconciled_by=None,
        beginning_balance=round(recon.beginning_balance, 2),
        payments_cleared_count=len(payments),
        payments_cleared_total=payments_total,
        deposits_cleared_count=len(deposits),
        deposits_cleared_total=deposits_total,
        ending_balance=ending,
        uncleared_as_of=uncleared_as_of,
        register_balance_as_of=register_as_of,
        cleared_after=cleared_after,
        uncleared_after=uncleared_after,
        register_balance_today=round(
            register_as_of + cleared_after + uncleared_after, 2
        ),
        today=date.today().isoformat(),
        details=details,
        additional=additional,
    )


def _format_date(iso: str) -> str:
    """`yyyy-mm-dd` as `mm/dd/yyyy`; anything else is passed through."""
    parts = iso.split("-")
    if len(parts) != 3:
        return iso
    year, month, day = parts
    return f"{month}/{day}/{year}"
