"""Time-tracking report routes."""

from datetime import date, datetime

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.company import Company
from app.schemas.report import CustomerReport
from app.services.customer_reports import build_customer_groups, format_period
from app.services.time_reports import time_activity_rows

router = APIRouter(prefix="/reports", tags=["reports"])

DEFAULT_COMPANY_ID = 1
DEFAULT_PERIOD = "This year to date"


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


def _parse_iso(value: str | None) -> str | None:
    if not value:
        return None
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None
    return value


def _report(
    db: Session,
    title: str,
    from_date: str | None,
    to_date: str | None,
    report_period: str,
    customer_id: int | None,
    billable_only: bool,
) -> CustomerReport:
    company = _get_company(db)
    today = date.today()
    start = _parse_iso(from_date) or today.replace(month=1, day=1).isoformat()
    end = _parse_iso(to_date) or today.isoformat()

    rows, amounts = time_activity_rows(
        db, DEFAULT_COMPANY_ID, start, end, customer_id, billable_only
    )
    groups, total = build_customer_groups(
        db,
        DEFAULT_COMPANY_ID,
        rows,
        amounts,
        customer_id,
        lambda group, own: group.time_rows.extend(own),
    )

    return CustomerReport(
        title=title,
        company_name=company.name,
        period_label=format_period(start, end),
        report_period=report_period,
        from_date=start,
        to_date=end,
        groups=groups,
        total=total,
    )


@router.get("/time-activities-by-customer", response_model=CustomerReport)
def get_time_activities_by_customer(
    from_date: str | None = None,
    to_date: str | None = None,
    report_period: str = DEFAULT_PERIOD,
    customer_id: int | None = None,
    db: Session = DbSession,
) -> CustomerReport:
    """Every time entry in a window, grouped by customer."""
    return _report(
        db,
        "Time Activities by Customer Detail",
        from_date,
        to_date,
        report_period,
        customer_id,
        billable_only=False,
    )


@router.get("/unbilled-time", response_model=CustomerReport)
def get_unbilled_time(
    from_date: str | None = None,
    to_date: str | None = None,
    report_period: str = DEFAULT_PERIOD,
    customer_id: int | None = None,
    db: Session = DbSession,
) -> CustomerReport:
    """
    Billable time not yet invoiced.

    Time entries carry no link to the invoice that billed them, so every
    billable entry counts as unbilled — the strongest statement the data
    supports.
    """
    return _report(
        db,
        "Unbilled time",
        from_date,
        to_date,
        report_period,
        customer_id,
        billable_only=True,
    )
