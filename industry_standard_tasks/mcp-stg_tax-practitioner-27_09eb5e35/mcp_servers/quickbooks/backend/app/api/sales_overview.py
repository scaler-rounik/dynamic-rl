"""Sales Overview API routes for the Sales & Get Paid overview page."""

from collections import defaultdict
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.clock import now
from app.clock import today as today_date
from app.config import settings
from app.models.transaction import Transaction
from app.models.user_action_favorite import UserActionFavorite
from app.schemas.sales_overview import (
    FavoritesResponse,
    FunnelData,
    IncomeDataPoint,
    IncomeOverTimeResponse,
    SalesOverviewResponse,
    SaveFavoritesRequest,
)
from app.services.invoice_status import overdue_filter

router = APIRouter(prefix="/sales", tags=["sales"])

DEFAULT_COMPANY_ID = 1


def _current_user_id() -> int:
    """The acting user, from apps.<app>.login.user_id via `settings`.

    Read through the shared setting rather than a local constant so this route and the
    MCP surface resolve the same identity — a hardcoded 1 here silently disagreed with
    whatever config.yaml declared, and with MCP, which reads settings.current_user_id.
    """
    return int(settings.current_user_id)


def _get_date_range(duration: str) -> tuple[datetime, datetime]:
    """Return (start, end) datetimes for the given duration key."""
    today = now()

    if duration == "last_week":
        return today - timedelta(days=6), today
    if duration == "last_30_days":
        return today - timedelta(days=29), today
    if duration == "this_month" or duration == "this_month_to_date":
        return datetime(today.year, today.month, 1), today
    if duration == "last_month":
        if today.month == 1:
            return datetime(today.year - 1, 12, 1), datetime(today.year, 1, 1) - timedelta(days=1)
        return datetime(today.year, today.month - 1, 1), datetime(today.year, today.month, 1) - timedelta(days=1)
    if duration == "this_quarter" or duration == "this_quarter_to_date":
        q = (today.month - 1) // 3
        return datetime(today.year, q * 3 + 1, 1), today
    if duration == "last_quarter":
        q = (today.month - 1) // 3
        if q == 0:
            return datetime(today.year - 1, 10, 1), datetime(today.year, 1, 1) - timedelta(days=1)
        sm = (q - 1) * 3 + 1
        return datetime(today.year, sm, 1), datetime(today.year, q * 3 + 1, 1) - timedelta(days=1)
    if duration in ("this_year", "this_year_to_date", "this_fiscal_year", "this_fiscal_year_to_date"):
        return datetime(today.year, 1, 1), today
    if duration in ("this_year_to_last_month", "this_fiscal_year_to_last_month"):
        end = datetime(today.year, today.month, 1) - timedelta(days=1)
        return datetime(today.year, 1, 1), end
    if duration in ("last_year", "last_fiscal_year"):
        return datetime(today.year - 1, 1, 1), datetime(today.year - 1, 12, 31)
    if duration == "last_12_months":
        return today - timedelta(days=365), today
    # Default: last_month
    if today.month == 1:
        return datetime(today.year - 1, 12, 1), datetime(today.year, 1, 1) - timedelta(days=1)
    return datetime(today.year, today.month - 1, 1), datetime(today.year, today.month, 1) - timedelta(days=1)


def _build_income_over_time(
    db: Session,
    duration: str,
) -> IncomeOverTimeResponse:
    """Build income-over-time chart data for the given duration."""
    start, end = _get_date_range(duration)
    start_str = start.strftime("%Y-%m-%d")
    end_str = end.strftime("%Y-%m-%d")

    income_txns = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type.in_(["Invoice", "Sales Receipt"]),
            Transaction.status.in_(["Paid", "Deposited", "Closed"]),
            Transaction.txn_date >= start_str,
            Transaction.txn_date <= end_str,
        )
        .all()
    )

    daily: dict[str, float] = defaultdict(float)
    for t in income_txns:
        daily[t.txn_date] += t.total

    # Generate continuous date range
    data_points: list[IncomeDataPoint] = []
    current = start
    while current <= end:
        date_str = current.strftime("%Y-%m-%d")
        data_points.append(IncomeDataPoint(date=date_str, amount=daily.get(date_str, 0.0)))
        current += timedelta(days=1)

    total_income = sum(t.total for t in income_txns)

    # Compare to same period prior year
    try:
        prev_start = start.replace(year=start.year - 1)
        prev_end = end.replace(year=end.year - 1)
    except ValueError:
        prev_start = start.replace(year=start.year - 1, day=28)
        prev_end = end.replace(year=end.year - 1, day=28)

    prev_txns = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type.in_(["Invoice", "Sales Receipt"]),
            Transaction.status.in_(["Paid", "Deposited", "Closed"]),
            Transaction.txn_date >= prev_start.strftime("%Y-%m-%d"),
            Transaction.txn_date <= prev_end.strftime("%Y-%m-%d"),
        )
        .all()
    )
    prev_income = sum(t.total for t in prev_txns)
    comparison_amount = abs(total_income - prev_income)
    comparison_positive = total_income >= prev_income
    comparison_period = prev_start.strftime("%b, %Y")

    duration_label = duration.replace("_", " ").replace("to date", "to date").title()

    return IncomeOverTimeResponse(
        total=total_income,
        label=duration_label,
        comparison_amount=comparison_amount,
        comparison_period=comparison_period,
        comparison_positive=comparison_positive,
        data_points=data_points,
        duration=duration,
    )


def _period_range(period: str) -> tuple[str | None, str | None]:
    """Return (start_date, end_date) ISO strings for a given period key.

    Unknown keys raise rather than falling through to an unfiltered (all-time)
    query, which would silently report figures far larger than the label claims.
    """
    today = today_date()
    if period == "last7days":
        return (today - timedelta(days=6)).isoformat(), today.isoformat()
    if period == "last30days":
        return (today - timedelta(days=29)).isoformat(), today.isoformat()
    if period == "last90days":
        return (today - timedelta(days=89)).isoformat(), today.isoformat()
    if period == "last12months":
        return (today - timedelta(days=364)).isoformat(), today.isoformat()
    if period == "this_month":
        return today.replace(day=1).isoformat(), today.isoformat()
    if period == "this_quarter":
        q_start_month = ((today.month - 1) // 3) * 3 + 1
        return today.replace(month=q_start_month, day=1).isoformat(), today.isoformat()
    if period == "this_year":
        return today.replace(month=1, day=1).isoformat(), today.isoformat()
    if period == "last_month":
        first = today.replace(day=1)
        last_end = first - timedelta(days=1)
        last_start = last_end.replace(day=1)
        return last_start.isoformat(), last_end.isoformat()
    if period == "last_quarter":
        q_start_month = ((today.month - 1) // 3) * 3 + 1
        q_start = today.replace(month=q_start_month, day=1)
        prev_end = q_start - timedelta(days=1)
        prev_start_month = ((prev_end.month - 1) // 3) * 3 + 1
        prev_start = prev_end.replace(month=prev_start_month, day=1)
        return prev_start.isoformat(), prev_end.isoformat()
    if period == "last_year":
        return today.replace(year=today.year - 1, month=1, day=1).isoformat(), today.replace(year=today.year - 1, month=12, day=31).isoformat()
    raise HTTPException(status_code=422, detail=f"Unsupported period: {period}")


@router.get("/overview", response_model=SalesOverviewResponse)
def get_sales_overview(
    db: Session = DbSession,
    period: str = Query("this_year", description="Date period filter for funnel data"),
) -> SalesOverviewResponse:
    """Return full sales overview data."""

    start_date, end_date = _period_range(period)

    base_filter = [Transaction.company_id == DEFAULT_COMPANY_ID]
    if start_date:
        base_filter.append(Transaction.txn_date >= start_date)
    if end_date:
        base_filter.append(Transaction.txn_date <= end_date)

    # Not paid invoices (exclude Voided to match transaction table "open" filter)
    not_paid_txns = (
        db.query(Transaction)
        .filter(
            *base_filter,
            Transaction.txn_type == "Invoice",
            ~Transaction.status.in_(["Paid", "Deposited", "Closed", "Voided"]),
        )
        .all()
    )
    # Same reasoning as overdue below — the tile drills through to a balance-summing
    # list, so partial payments must be deducted here as well.
    not_paid_amount = sum(
        (t.balance_due if t.balance_due is not None else t.total)
        for t in not_paid_txns
    )

    # Overdue invoices within the period date range
    _today = today_date()
    overdue_in_range_txns = (
        db.query(Transaction)
        .filter(
            *base_filter,
            Transaction.txn_type == "Invoice",
            overdue_filter(_today),
        )
        .all()
    )
    # balance_due, not total: the funnel tile is what the customer still owes, and it
    # drills through to a list that sums balances. Summing totals ignored partial
    # payments, so the tile read higher than the list it linked to.
    overdue_invoices_amount = sum(
        (t.balance_due if t.balance_due is not None else t.total)
        for t in overdue_in_range_txns
    )

    # Paid — matches transaction table status=paid filter (Payment + Sales Receipt types)
    paid_txns = (
        db.query(Transaction)
        .filter(
            *base_filter,
            Transaction.txn_type.in_(["Payment", "Sales Receipt"]),
        )
        .all()
    )
    paid_amount = sum(t.total for t in paid_txns)
    paid_count = len(paid_txns)

    # Deposited — only cash-movement types (receipts/payments) with Deposited/Closed status
    deposited_txns = (
        db.query(Transaction)
        .filter(
            *base_filter,
            Transaction.txn_type.in_(["Invoice", "Sales Receipt", "Payment"]),
            Transaction.status.in_(["Deposited", "Closed"]),
        )
        .all()
    )
    deposited_amount = sum(t.total for t in deposited_txns)
    deposited_count = len(deposited_txns)

    # Overdue invoices — same rule, without the period date range
    overdue_txns = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type == "Invoice",
            overdue_filter(_today),
        )
        .all()
    )
    overdue_amount = sum(t.balance_due for t in overdue_txns)
    overdue_count = len(overdue_txns)

    income_over_time = _build_income_over_time(db, "last_month")

    return SalesOverviewResponse(
        funnel=FunnelData(
            not_paid_amount=not_paid_amount,
            overdue_invoices_amount=overdue_invoices_amount,
            paid_amount=paid_amount,
            paid_count=paid_count,
            deposited_amount=deposited_amount,
            deposited_count=deposited_count,
        ),
        income_over_time=income_over_time,
        overdue_amount=overdue_amount,
        overdue_count=overdue_count,
    )


@router.get("/overview/income-over-time", response_model=IncomeOverTimeResponse)
def get_income_over_time(
    duration: str = Query(default="last_month"),
    db: Session = DbSession,
) -> IncomeOverTimeResponse:
    """Return income-over-time chart data for the given duration."""
    return _build_income_over_time(db, duration)


@router.get("/overview/favorites", response_model=FavoritesResponse)
def get_favorites(db: Session = DbSession) -> FavoritesResponse:
    """Return the ordered list of favorite create-action IDs for the current user."""
    user_id = _current_user_id()
    rows = (
        db.query(UserActionFavorite)
        .filter(UserActionFavorite.user_id == user_id)
        .order_by(UserActionFavorite.sort_order)
        .all()
    )
    return FavoritesResponse(favorites=[r.action_id for r in rows])


@router.post("/overview/favorites", response_model=FavoritesResponse)
def save_favorites(
    body: SaveFavoritesRequest,
    db: Session = DbSession,
) -> FavoritesResponse:
    """Save the ordered list of favorite create-action IDs for the current user."""
    user_id = _current_user_id()

    # Delete existing favorites for this user
    db.query(UserActionFavorite).filter(UserActionFavorite.user_id == user_id).delete()

    # Insert new favorites in order
    for index, action_id in enumerate(body.favorites):
        db.add(
            UserActionFavorite(
                user_id=user_id,
                action_id=action_id,
                sort_order=index,
            )
        )

    db.commit()
    return FavoritesResponse(favorites=body.favorites)
