"""Tax rate API routes."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.tax_rate import TaxRate
from app.schemas.tax_rate import (
    TaxRateCreate,
    TaxRateList,
    TaxRateResponse,
)

router = APIRouter(prefix="/tax-rates", tags=["tax-rates"])


@router.get("", response_model=TaxRateList)
def list_tax_rates(db: Session = DbSession) -> TaxRateList:
    """List all tax rates."""
    rates = db.query(TaxRate).order_by(TaxRate.name.asc()).all()
    return TaxRateList(
        tax_rates=[TaxRateResponse.model_validate(r) for r in rates]
    )


@router.post("", response_model=TaxRateResponse, status_code=201)
def create_tax_rate(
    body: TaxRateCreate, db: Session = DbSession
) -> TaxRateResponse:
    """Create a new tax rate."""
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required.")

    existing = (
        db.query(TaxRate)
        .filter(func.lower(TaxRate.name) == name.lower())
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=400,
            detail="Another tax rate is already using this name. Please use a different name.",
        )

    rate = TaxRate(name=name, percent=body.percent)
    db.add(rate)
    db.commit()
    db.refresh(rate)
    return TaxRateResponse.model_validate(rate)
