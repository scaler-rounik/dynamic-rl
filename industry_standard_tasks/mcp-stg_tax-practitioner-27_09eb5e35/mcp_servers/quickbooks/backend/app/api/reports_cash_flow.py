"""Statement of Cash Flows routes."""

from datetime import date, datetime

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.company import Company
from app.schemas.report_cash_flow import CashFlowReport
from app.services.cash_flow import build_report
from app.services.profit_and_loss import period_label

router = APIRouter(prefix="/reports", tags=["reports"])

DEFAULT_COMPANY_ID = 1
DEFAULT_PERIOD = "This year to date"
ACCRUAL = "Accrual"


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


@router.get("/cash-flow", response_model=CashFlowReport)
def get_cash_flow(
    from_date: str | None = None,
    to_date: str | None = None,
    report_period: str = DEFAULT_PERIOD,
    accounting_method: str = ACCRUAL,
    db: Session = DbSession,
) -> CashFlowReport:
    """Where cash came from and went over the period."""
    company = _get_company(db)
    today = date.today()
    start = _parse_iso(from_date) or today.replace(month=1, day=1).isoformat()
    end = _parse_iso(to_date) or today.isoformat()
    method = "Cash" if accounting_method == "Cash" else ACCRUAL

    return build_report(
        db,
        DEFAULT_COMPANY_ID,
        company.name,
        start,
        end,
        report_period,
        method,
        period_label(start, end),
    )
