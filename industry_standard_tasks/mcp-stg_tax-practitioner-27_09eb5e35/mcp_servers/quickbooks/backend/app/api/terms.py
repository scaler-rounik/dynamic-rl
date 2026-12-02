"""Term API routes."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.term import Term
from app.models.payment_term import PaymentTerm
from app.schemas.term import TermCreate, TermList, TermResponse

DEFAULT_COMPANY_ID = 1

router = APIRouter(prefix="/terms", tags=["terms"])


@router.get("", response_model=TermList)
def list_terms(db: Session = DbSession) -> TermList:
    """List all active terms."""
    terms = (
        db.query(Term)
        .filter(Term.is_active.is_(True))
        .order_by(Term.id)
        .all()
    )
    return TermList(
        terms=[TermResponse.model_validate(t) for t in terms],
        total=len(terms),
    )


@router.post("", response_model=TermResponse, status_code=201)
def create_term(
    body: TermCreate, db: Session = DbSession
) -> TermResponse:
    """Create a new term."""
    existing = (
        db.query(Term)
        .filter(Term.name == body.name, Term.is_active.is_(True))
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="Term already exists")

    t = Term(name=body.name)
    db.add(t)
    db.flush()

    # Sync: also create in payment_terms if not exists
    pt_exists = db.query(PaymentTerm).filter(
        PaymentTerm.company_id == DEFAULT_COMPANY_ID,
        PaymentTerm.name == body.name,
    ).first()
    if not pt_exists:
        # Carry the full due configuration across. Mirroring only the name drops the
        # due days the Bill form collected, leaving payment_terms.due_days NULL.
        db.add(
            PaymentTerm(
                company_id=DEFAULT_COMPANY_ID,
                name=body.name,
                due_type=body.due_type,
                due_days=body.due_days,
                day_of_month=body.day_of_month,
                days_of_due_date=body.days_of_due_date,
            )
        )

    db.commit()
    db.refresh(t)
    return TermResponse.model_validate(t)
