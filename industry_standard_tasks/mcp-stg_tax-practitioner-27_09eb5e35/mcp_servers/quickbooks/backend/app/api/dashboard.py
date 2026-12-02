"""Dashboard API route."""

from datetime import date, datetime, timedelta

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func as sa_func
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.clock import today
from app.models.account import Account
from app.models.transaction import Transaction
from app.schemas.dashboard import (
    BankAccountSummary,
    DashboardResponse,
    ProfitAndLossPeriodSummary,
    ProfitAndLossSummary,
    TransactionSummary,
)
from app.services.invoice_status import open_filter, overdue_filter
from app.services.profit_and_loss import income_and_expenses

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

DEFAULT_COMPANY_ID = 1

# Cash actually received — an invoice being issued is not a payment
PAYMENT_TYPES = ["Payment", "Sales Receipt"]


def _this_week_range(day: date) -> tuple[str, str]:
    """Sunday-through-today range, matching the feed's 'this week' copy."""
    week_start = day - timedelta(days=(day.weekday() + 1) % 7)
    return week_start.isoformat(), day.isoformat()


def _last_month_range(day: date) -> tuple[str, str]:
    """First through last day of the previous calendar month."""
    end = day.replace(day=1) - timedelta(days=1)
    return end.replace(day=1).isoformat(), end.isoformat()


def _require_iso(value: str, field: str) -> str:
    """Reject a malformed date rather than widening the query to all time."""
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(
            status_code=422, detail=f"{field} must be an ISO date (YYYY-MM-DD)"
        ) from None
    return value


@router.get("", response_model=DashboardResponse)
def get_dashboard(db: Session = DbSession) -> DashboardResponse:
    """Return aggregated dashboard data."""

    # Bank & credit card accounts
    bank_types = ["Bank", "Credit Card"]
    bank_accounts_orm = (
        db.query(Account)
        .filter(
            Account.company_id == DEFAULT_COMPANY_ID,
            Account.account_type.in_(bank_types),
            Account.is_active.is_(True),
        )
        .order_by(Account.name)
        .all()
    )
    # Count transactions per account
    txn_counts: dict[int, int] = {}
    txn_count_rows = (
        db.query(Transaction.account_id, sa_func.count(Transaction.id))
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.account_id.isnot(None),
        )
        .group_by(Transaction.account_id)
        .all()
    )
    for account_id, count in txn_count_rows:
        txn_counts[account_id] = count

    bank_accounts = [
        BankAccountSummary(
            id=a.id,
            name=a.name,
            balance=a.balance,
            account_type=a.account_type,
            bank_balance=a.bank_balance if a.bank_balance is not None else a.balance,
            posted_balance=a.balance,
            transaction_count=txn_counts.get(a.id, 0),
            last_updated_minutes=0,
            comment_count=0,
        )
        for a in bank_accounts_orm
    ]

    # Overdue invoices — derived from due_date via the shared rule
    overdue_txns = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type == "Invoice",
            overdue_filter(today()),
        )
        .all()
    )
    overdue_invoices_amount = sum(t.balance_due for t in overdue_txns)
    overdue_invoices_count = len(overdue_txns)

    # Open invoices (not paid, deposited, closed or voided)
    open_txns = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type == "Invoice",
            open_filter(),
        )
        .all()
    )
    open_invoices_count = len(open_txns)
    open_invoices_amount = sum(t.balance_due for t in open_txns)

    # Income and expenses come off the ledger the Profit and Loss report reads,
    # so Home and the report always quote the same figure — including revenue
    # posted by a journal entry, which has no sales document behind it.
    total_income, total_expenses = income_and_expenses(db, DEFAULT_COMPANY_ID)
    net_income = round(total_income - total_expenses, 2)

    # Period-scoped figures for the Business Feed cards, which describe a
    # specific window ("this week", "last month") rather than all time
    current_day = today()
    week_start, week_end = _this_week_range(current_day)
    payments_this_week = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type.in_(PAYMENT_TYPES),
            Transaction.txn_date >= week_start,
            Transaction.txn_date <= week_end,
        )
        .all()
    )
    payments_this_week_amount = sum(t.total for t in payments_this_week)

    lm_start, lm_end = _last_month_range(current_day)
    lm_income, lm_expenses = income_and_expenses(
        db, DEFAULT_COMPANY_ID, lm_start, lm_end
    )
    net_income_last_month = round(lm_income - lm_expenses, 2)

    # Recent transactions (last 10)
    recent_txns_orm = (
        db.query(Transaction)
        .filter(Transaction.company_id == DEFAULT_COMPANY_ID)
        .order_by(Transaction.txn_date.desc())
        .limit(10)
        .all()
    )
    recent_transactions = [
        TransactionSummary(
            id=t.id,
            txn_type=t.txn_type,
            date=t.txn_date or "",
            total=t.total,
            status=t.status or "",
        )
        for t in recent_txns_orm
    ]

    return DashboardResponse(
        total_income=total_income,
        total_expenses=total_expenses,
        net_income=net_income,
        payments_this_week_amount=payments_this_week_amount,
        payments_this_week_count=len(payments_this_week),
        net_income_last_month=net_income_last_month,
        open_invoices=open_invoices_count,
        overdue_invoices=overdue_invoices_count,
        open_invoices_amount=open_invoices_amount,
        overdue_invoices_amount=overdue_invoices_amount,
        recent_transactions=recent_transactions,
        bank_accounts=bank_accounts,
        profit_and_loss=ProfitAndLossSummary(
            income=total_income,
            expenses=total_expenses,
            net_income=net_income,
        ),
    )


@router.get("/profit-and-loss", response_model=ProfitAndLossPeriodSummary)
def get_dashboard_profit_and_loss(
    from_date: str = Query(..., description="Inclusive window start (YYYY-MM-DD)"),
    to_date: str = Query(..., description="Inclusive window end (YYYY-MM-DD)"),
    compare_from_date: str = Query(..., description="Prior window start (YYYY-MM-DD)"),
    compare_to_date: str = Query(..., description="Prior window end (YYYY-MM-DD)"),
    db: Session = DbSession,
) -> ProfitAndLossPeriodSummary:
    """Profit & loss figures for the dashboard widget's selected period."""
    start = _require_iso(from_date, "from_date")
    end = _require_iso(to_date, "to_date")
    prior_start = _require_iso(compare_from_date, "compare_from_date")
    prior_end = _require_iso(compare_to_date, "compare_to_date")

    income, expenses = income_and_expenses(db, DEFAULT_COMPANY_ID, start, end)
    prior_income, prior_expenses = income_and_expenses(
        db, DEFAULT_COMPANY_ID, prior_start, prior_end
    )

    return ProfitAndLossPeriodSummary(
        from_date=start,
        to_date=end,
        income=income,
        expenses=expenses,
        net_income=round(income - expenses, 2),
        prior_income=prior_income,
        prior_expenses=prior_expenses,
        prior_net_income=round(prior_income - prior_expenses, 2),
    )
