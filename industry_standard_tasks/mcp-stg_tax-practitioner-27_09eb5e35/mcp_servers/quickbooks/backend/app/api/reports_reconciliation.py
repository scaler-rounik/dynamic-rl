"""Reconciliation Report routes."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.account import Account
from app.models.company import Company
from app.models.reconciliation import Reconciliation
from app.schemas.report_reconciliation import (
    ReconciliationReport,
    ReconciliationReportList,
    ReconciliationReportListItem,
)
from app.services.reconciliation_report import build_report

router = APIRouter(prefix="/reports", tags=["reports"])

DEFAULT_COMPANY_ID = 1


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


def _completed(db: Session) -> list[Reconciliation]:
    return (
        db.query(Reconciliation)
        .filter(
            Reconciliation.company_id == DEFAULT_COMPANY_ID,
            Reconciliation.status == "completed",
        )
        .order_by(Reconciliation.completed_date.desc(), Reconciliation.id.desc())
        .all()
    )


@router.get("/reconciliation-reports", response_model=ReconciliationReportList)
def list_reconciliation_reports(
    account_id: int | None = None, db: Session = DbSession
) -> ReconciliationReportList:
    """Completed reconciliations, newest first, optionally for one account."""
    names = {
        account.id: (account.display_name or account.name)
        for account in db.query(Account)
        .filter(Account.company_id == DEFAULT_COMPANY_ID)
        .all()
    }

    items = [
        ReconciliationReportListItem(
            reconciliation_id=recon.id,
            account_id=recon.account_id,
            account_name=names.get(recon.account_id, ""),
            statement_date=recon.statement_date,
            reconciled_on=recon.completed_date,
            ending_balance=round(recon.statement_balance, 2),
        )
        for recon in _completed(db)
        if account_id is None or recon.account_id == account_id
    ]
    return ReconciliationReportList(items=items)


@router.get("/reconciliation", response_model=ReconciliationReport)
def get_reconciliation_report(
    reconciliation_id: int | None = None,
    account_id: int | None = None,
    db: Session = DbSession,
) -> ReconciliationReport:
    """
    One reconciliation's report.

    With no `reconciliation_id` the newest completed reconciliation is used —
    for the account named by `account_id` when one is given.
    """
    company = _get_company(db)

    if reconciliation_id is not None:
        recon = (
            db.query(Reconciliation)
            .filter(
                Reconciliation.id == reconciliation_id,
                Reconciliation.company_id == DEFAULT_COMPANY_ID,
            )
            .first()
        )
    else:
        recon = next(
            (
                candidate
                for candidate in _completed(db)
                if account_id is None or candidate.account_id == account_id
            ),
            None,
        )

    if not recon:
        raise HTTPException(status_code=404, detail="Reconciliation not found")

    return build_report(db, company, recon)
