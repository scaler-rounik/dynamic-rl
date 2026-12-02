"""Audit Log routes."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.company import Company
from app.schemas.report_audit_log import AuditLogResponse, AuditSearchResults
from app.services.audit_log import build_entries
from app.services.audit_search import search as search_records

router = APIRouter(prefix="/reports", tags=["reports"])

DEFAULT_COMPANY_ID = 1


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


@router.get("/audit-log", response_model=AuditLogResponse)
def get_audit_log(
    from_date: str | None = None,
    to_date: str | None = None,
    category: str | None = None,
    search: str | None = None,
    user: str | None = None,
    transaction_id: int | None = None,
    name: str | None = None,
    page: int = 1,
    page_size: int = 50,
    db: Session = DbSession,
) -> AuditLogResponse:
    """Changes made to records, newest first, one page at a time."""
    company = _get_company(db)
    identity = company.email or company.name

    entries = build_entries(
        db,
        DEFAULT_COMPANY_ID,
        identity,
        from_date,
        to_date,
        category,
        search,
        user,
        transaction_id,
        name,
    )

    total = len(entries)
    size = max(1, page_size)
    start = max(0, (max(1, page) - 1) * size)
    window = entries[start : start + size]

    return AuditLogResponse(
        company_name=company.name,
        users=[identity],
        total=total,
        first=start + 1 if window else 0,
        last=start + len(window),
        entries=window,
    )


@router.get("/audit-log/search", response_model=AuditSearchResults)
def get_audit_log_search(q: str = "", db: Session = DbSession) -> AuditSearchResults:
    """Transactions and contacts matching what has been typed so far."""
    return search_records(db, DEFAULT_COMPANY_ID, q)
