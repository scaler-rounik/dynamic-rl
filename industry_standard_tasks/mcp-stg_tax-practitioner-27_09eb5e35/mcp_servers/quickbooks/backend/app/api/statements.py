"""Customer statement API routes (FR-036)."""

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.api.deps import DbSession
from app.models.company import Company
from app.models.customer import Customer
from app.models.invoice import Invoice
from app.models.statement import Statement
from app.schemas.statement import (
    StatementCandidate,
    StatementCandidateList,
    StatementCreate,
    StatementList,
    StatementResponse,
)

router = APIRouter(prefix="/statements", tags=["statements"])

DEFAULT_COMPANY_ID = 1


def _open_balances(db: Session, customer_ids: list[int]) -> dict[int, float]:
    """Open balance per customer, matching the Customers page exactly.

    Derived from non-voided invoices rather than Customer.balance so the figures
    on a statement always agree with what the customer list shows.
    """
    if not customer_ids:
        return {}
    rows = (
        db.query(Invoice.customer_id, func.sum(Invoice.balance_due))
        .filter(
            Invoice.customer_id.in_(customer_ids),
            Invoice.company_id == DEFAULT_COMPANY_ID,
            Invoice.status != "Voided",
        )
        .group_by(Invoice.customer_id)
        .all()
    )
    return {cid: round(total or 0.0, 2) for cid, total in rows}


def _parse_ids(raw: str | None) -> list[int]:
    """Parse "1,2,3" into ids, ignoring anything non-numeric."""
    if not raw:
        return []
    ids: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            ids.append(int(part))
    return ids


@router.get("/candidates", response_model=StatementCandidateList)
def list_statement_candidates(
    db: Session = DbSession,
    customerIds: str | None = Query(  # noqa: N803 - mirrors the reference query param
        default=None, description="Comma-separated customer ids; omit for all with a balance"
    ),
) -> StatementCandidateList:
    """Recipients for the Create Statements screen, with balances and total."""
    requested = _parse_ids(customerIds)

    query = db.query(Customer).filter(Customer.company_id == DEFAULT_COMPANY_ID)
    if requested:
        query = query.filter(Customer.id.in_(requested))
    customers = query.order_by(Customer.display_name).all()

    balances = _open_balances(db, [c.id for c in customers])

    # With no explicit selection, statements only make sense where money is owed.
    if not requested:
        customers = [c for c in customers if balances.get(c.id, 0.0) > 0]

    candidates = [
        StatementCandidate(
            customer_id=c.id,
            display_name=c.display_name,
            email=c.email,
            balance=balances.get(c.id, 0.0),
        )
        for c in customers
    ]
    return StatementCandidateList(
        candidates=candidates,
        total_balance=round(sum(c.balance for c in candidates), 2),
        customer_count=len(candidates),
    )


@router.get("", response_model=StatementList)
def list_statements(db: Session = DbSession) -> StatementList:
    """List generated statements, newest first."""
    rows = (
        db.query(Statement)
        .options(joinedload(Statement.customer))
        .filter(Statement.company_id == DEFAULT_COMPANY_ID)
        .order_by(Statement.created_at.desc(), Statement.id.desc())
        .all()
    )
    return StatementList(
        statements=[_to_response(row) for row in rows],
        total=len(rows),
    )


def _to_response(row: Statement) -> StatementResponse:
    resp = StatementResponse.model_validate(row)
    resp.customer_name = row.customer.display_name if row.customer else None
    return resp


@router.post("", response_model=StatementList, status_code=201)
def create_statements(payload: StatementCreate, db: Session = DbSession) -> StatementList:
    """Generate one statement per selected recipient."""
    if not db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first():
        raise HTTPException(status_code=404, detail="Company not found")

    customer_ids = [r.customer_id for r in payload.recipients]
    customers = {
        c.id: c
        for c in db.query(Customer)
        .filter(
            Customer.id.in_(customer_ids),
            Customer.company_id == DEFAULT_COMPANY_ID,
        )
        .all()
    }
    missing = [cid for cid in customer_ids if cid not in customers]
    if missing:
        raise HTTPException(
            status_code=404, detail=f"Customer not found: {', '.join(map(str, missing))}"
        )

    balances = _open_balances(db, customer_ids)
    status = "Sent" if payload.send else "Saved"

    created: list[Statement] = []
    for recipient in payload.recipients:
        customer = customers[recipient.customer_id]
        row = Statement(
            company_id=DEFAULT_COMPANY_ID,
            customer_id=customer.id,
            statement_type=payload.statement_type,
            statement_date=payload.statement_date,
            start_date=payload.start_date,
            end_date=payload.end_date,
            email=recipient.email or customer.email,
            balance=balances.get(customer.id, 0.0),
            status=status,
        )
        db.add(row)
        created.append(row)

    db.commit()
    for row in created:
        db.refresh(row)

    return StatementList(
        statements=[_to_response(row) for row in created],
        total=len(created),
    )
