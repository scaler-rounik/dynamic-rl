"""Payment terms API routes."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.payment_term import PaymentTerm
from app.models.term import Term
from app.schemas.payment_term import (
    PaymentTermCreate,
    PaymentTermList,
    PaymentTermResponse,
)

router = APIRouter(prefix="/payment-terms", tags=["payment-terms"])

DEFAULT_COMPANY_ID = 1


@router.get("", response_model=PaymentTermList)
def list_payment_terms(db: Session = DbSession) -> PaymentTermList:
    """List all payment terms for the company."""
    terms = (
        db.query(PaymentTerm)
        .filter(PaymentTerm.company_id == DEFAULT_COMPANY_ID, PaymentTerm.is_active.is_(True))
        .order_by(PaymentTerm.id.asc())
        .all()
    )
    return PaymentTermList(
        terms=[PaymentTermResponse.model_validate(t) for t in terms],
        total=len(terms),
    )


@router.post("", response_model=PaymentTermResponse, status_code=201)
def create_payment_term(
    body: PaymentTermCreate, db: Session = DbSession
) -> PaymentTermResponse:
    """Create a new payment term."""
    existing = (
        db.query(PaymentTerm)
        .filter(
            PaymentTerm.company_id == DEFAULT_COMPANY_ID,
            PaymentTerm.name == body.name.strip(),
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=400, detail="A payment term with this name already exists."
        )

    term = PaymentTerm(
        company_id=DEFAULT_COMPANY_ID,
        name=body.name.strip(),
        due_type=body.due_type,
        due_days=body.due_days,
        day_of_month=body.day_of_month,
        days_of_due_date=body.days_of_due_date,
        discount_days=body.discount_days,
        discount_percent=body.discount_percent,
    )
    db.add(term)
    db.flush()

    # Sync: also create in terms table if not exists
    t_exists = db.query(Term).filter(Term.name == body.name.strip(), Term.is_active.is_(True)).first()
    if not t_exists:
        db.add(Term(name=body.name.strip()))

    db.commit()
    db.refresh(term)
    return PaymentTermResponse.model_validate(term)
