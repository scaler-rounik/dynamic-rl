"""Contractor API routes."""

from decimal import Decimal

from fastapi import APIRouter, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.company import Company
from app.models.contractor import Contractor, ContractorPayment
from app.models.transaction import Transaction
from app.models.vendor import Vendor
from app.schemas.contractor import (
    ContractorCreate,
    ContractorList,
    ContractorPaymentCreate,
    ContractorPaymentList,
    ContractorPaymentResponse,
    ContractorResponse,
    ContractorUpdate,
)

router = APIRouter(prefix="/contractors", tags=["contractors"])

DEFAULT_COMPANY_ID = 1


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


@router.get("", response_model=ContractorList)
def list_contractors(
    status: str | None = None,
    db: Session = DbSession,
) -> ContractorList:
    """List all contractors."""
    query = db.query(Contractor).filter(Contractor.company_id == DEFAULT_COMPANY_ID)

    if status is not None:
        query = query.filter(Contractor.status == status)

    contractors = query.order_by(Contractor.display_name).all()
    return ContractorList(
        contractors=[ContractorResponse.model_validate(c) for c in contractors],
        total=len(contractors),
    )


@router.get("/{contractor_id}", response_model=ContractorResponse)
def get_contractor(
    contractor_id: int, db: Session = DbSession
) -> ContractorResponse:
    """Get a single contractor by ID."""
    contractor = (
        db.query(Contractor)
        .filter(
            Contractor.id == contractor_id,
            Contractor.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not contractor:
        raise HTTPException(status_code=404, detail="Contractor not found")
    return ContractorResponse.model_validate(contractor)


@router.post("", response_model=ContractorResponse, status_code=201)
def create_contractor(
    body: ContractorCreate, db: Session = DbSession
) -> ContractorResponse:
    """Create a new contractor."""
    _get_company(db)

    # Duplicate check: display_name must be unique within the company
    existing = (
        db.query(Contractor)
        .filter(
            Contractor.company_id == DEFAULT_COMPANY_ID,
            Contractor.display_name == body.display_name,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=409,
            detail="A contractor with this name already exists.",
        )

    # Duplicate check: email must be unique if provided
    if body.email:
        existing_email = (
            db.query(Contractor)
            .filter(
                Contractor.company_id == DEFAULT_COMPANY_ID,
                Contractor.email == body.email,
            )
            .first()
        )
        if existing_email:
            raise HTTPException(
                status_code=409,
                detail="A contractor with this email already exists.",
            )

    contractor = Contractor(company_id=DEFAULT_COMPANY_ID, **body.model_dump())
    db.add(contractor)
    db.commit()
    db.refresh(contractor)
    return ContractorResponse.model_validate(contractor)


@router.patch("/{contractor_id}", response_model=ContractorResponse)
def update_contractor(
    contractor_id: int, body: ContractorUpdate, db: Session = DbSession
) -> ContractorResponse:
    """Partially update a contractor."""
    contractor = (
        db.query(Contractor)
        .filter(
            Contractor.id == contractor_id,
            Contractor.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not contractor:
        raise HTTPException(status_code=404, detail="Contractor not found")

    update_data = body.model_dump(exclude_unset=True)

    # Check for unpaid bills before marking inactive
    if update_data.get("status") == "inactive":
        unpaid_count = (
            db.query(Transaction)
            .outerjoin(Vendor, Transaction.vendor_id == Vendor.id)
            .filter(
                Transaction.company_id == DEFAULT_COMPANY_ID,
                Transaction.txn_type == "Bill",
                Transaction.balance_due > 0,
                or_(
                    Vendor.display_name == contractor.display_name,
                    Transaction.payee_name == contractor.display_name,
                ),
            )
            .count()
        )
        if unpaid_count > 0:
            raise HTTPException(
                status_code=409,
                detail="This contractor has an unpaid invoice or bill. "
                "You'll need to take care of that before we can make them inactive.",
            )

    for field, value in update_data.items():
        setattr(contractor, field, value)

    db.commit()
    db.refresh(contractor)
    return ContractorResponse.model_validate(contractor)


@router.delete("/{contractor_id}")
def delete_contractor(
    contractor_id: int, db: Session = DbSession
) -> dict[str, bool]:
    """Delete a contractor."""
    contractor = (
        db.query(Contractor)
        .filter(
            Contractor.id == contractor_id,
            Contractor.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not contractor:
        raise HTTPException(status_code=404, detail="Contractor not found")

    db.delete(contractor)
    db.commit()
    return {"ok": True}


# --- Contractor Payments ---


@router.get(
    "/{contractor_id}/payments", response_model=ContractorPaymentList
)
def list_contractor_payments(
    contractor_id: int,
    db: Session = DbSession,
) -> ContractorPaymentList:
    """List payments for a contractor."""
    contractor = (
        db.query(Contractor)
        .filter(
            Contractor.id == contractor_id,
            Contractor.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not contractor:
        raise HTTPException(status_code=404, detail="Contractor not found")

    payments = (
        db.query(ContractorPayment)
        .filter(ContractorPayment.contractor_id == contractor_id)
        .order_by(
            ContractorPayment.pay_date.desc(),
            ContractorPayment.created_at.desc(),
            ContractorPayment.id.desc(),
        )
        .all()
    )

    total_amount = float(sum((p.amount for p in payments), Decimal("0.00")))
    return ContractorPaymentList(
        payments=[ContractorPaymentResponse.model_validate(p) for p in payments],
        total=len(payments),
        total_amount=total_amount,
    )


@router.post(
    "/{contractor_id}/payments",
    response_model=ContractorPaymentResponse,
    status_code=201,
)
def create_contractor_payment(
    contractor_id: int,
    body: ContractorPaymentCreate,
    db: Session = DbSession,
) -> ContractorPaymentResponse:
    """Create a payment for a contractor."""
    contractor = (
        db.query(Contractor)
        .filter(
            Contractor.id == contractor_id,
            Contractor.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not contractor:
        raise HTTPException(status_code=404, detail="Contractor not found")

    payment = ContractorPayment(contractor_id=contractor_id, **body.model_dump())
    db.add(payment)
    db.commit()
    db.refresh(payment)
    return ContractorPaymentResponse.model_validate(payment)
