"""Company API routes."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.company import Company
from app.schemas.company import CompanyResponse, CompanyUpdate

router = APIRouter(prefix="/company", tags=["company"])

DEFAULT_COMPANY_ID = 1


@router.get("", response_model=CompanyResponse)
def get_company(db: Session = DbSession) -> CompanyResponse:
    """Get the current company info."""
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return CompanyResponse.model_validate(company)


@router.patch("", response_model=CompanyResponse)
def update_company(
    body: CompanyUpdate, db: Session = DbSession
) -> CompanyResponse:
    """Update company info."""
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(company, key, value)

    db.commit()
    db.refresh(company)
    return CompanyResponse.model_validate(company)
