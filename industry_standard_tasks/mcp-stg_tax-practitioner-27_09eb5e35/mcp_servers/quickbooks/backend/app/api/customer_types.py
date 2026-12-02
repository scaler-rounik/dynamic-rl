"""Customer type API routes."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.customer_type import CustomerType
from app.schemas.customer_type import (
    CustomerTypeCreate,
    CustomerTypeList,
    CustomerTypeResponse,
)

router = APIRouter(prefix="/customer-types", tags=["customer-types"])


@router.get("", response_model=CustomerTypeList)
def list_customer_types(db: Session = DbSession) -> CustomerTypeList:
    """List all customer types."""
    types = (
        db.query(CustomerType).order_by(CustomerType.name.asc()).all()
    )
    return CustomerTypeList(
        customer_types=[CustomerTypeResponse.model_validate(t) for t in types],
        total=len(types),
    )


@router.post("", response_model=CustomerTypeResponse, status_code=201)
def create_customer_type(
    body: CustomerTypeCreate, db: Session = DbSession
) -> CustomerTypeResponse:
    """Create a new customer type."""
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required.")

    existing = (
        db.query(CustomerType)
        .filter(func.lower(CustomerType.name) == name.lower())
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=400,
            detail="A customer type with this name already exists.",
        )

    customer_type = CustomerType(name=name)
    db.add(customer_type)
    db.commit()
    db.refresh(customer_type)
    return CustomerTypeResponse.model_validate(customer_type)
