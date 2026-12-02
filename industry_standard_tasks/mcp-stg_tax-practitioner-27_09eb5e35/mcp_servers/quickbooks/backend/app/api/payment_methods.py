"""Payment method API routes."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.payment_method import PaymentMethod
from app.schemas.payment_method import (
    PaymentMethodCreate,
    PaymentMethodList,
    PaymentMethodResponse,
)

router = APIRouter(prefix="/payment-methods", tags=["payment-methods"])

DEFAULT_COMPANY_ID = 1


@router.get("", response_model=PaymentMethodList)
def list_payment_methods(db: Session = DbSession) -> PaymentMethodList:
    """List all payment methods for the current company."""
    methods = (
        db.query(PaymentMethod)
        .filter(
            PaymentMethod.company_id == DEFAULT_COMPANY_ID,
            PaymentMethod.is_active.is_(True),
        )
        .order_by(PaymentMethod.name.asc())
        .all()
    )
    return PaymentMethodList(
        payment_methods=[PaymentMethodResponse.model_validate(m) for m in methods],
        total=len(methods),
    )


@router.post("", response_model=PaymentMethodResponse, status_code=201)
def create_payment_method(
    body: PaymentMethodCreate, db: Session = DbSession
) -> PaymentMethodResponse:
    """Create a new payment method."""
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required.")

    existing = (
        db.query(PaymentMethod)
        .filter(PaymentMethod.name == name, PaymentMethod.is_active.is_(True))
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=400,
            detail="Another payment method is already using this name. Please use a different name.",
        )

    method = PaymentMethod(
        company_id=DEFAULT_COMPANY_ID,
        name=name,
        is_credit_card=body.is_credit_card,
    )
    db.add(method)
    db.commit()
    db.refresh(method)
    return PaymentMethodResponse.model_validate(method)
