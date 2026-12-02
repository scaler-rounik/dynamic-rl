"""Routing number lookup and validation API."""

from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.bank_routing_number import BankRoutingNumber
from app.schemas.bank_routing_number import (
    BankRoutingNumberResponse,
    BankRoutingValidation,
)

router = APIRouter(prefix="/routing-numbers", tags=["routing-numbers"])


@router.get("/{routing_number}", response_model=BankRoutingNumberResponse)
def lookup_routing_number(
    routing_number: str, db: Session = DbSession
) -> BankRoutingNumberResponse:
    """Look up a routing number and return the bank info."""
    record = (
        db.query(BankRoutingNumber)
        .filter(BankRoutingNumber.routing_number == routing_number)
        .first()
    )
    if not record:
        return BankRoutingNumberResponse(
            routing_number=routing_number,
            bank_name="",
            is_valid=False,
        )
    return BankRoutingNumberResponse(
        routing_number=record.routing_number,
        bank_name=record.bank_name,
        city=record.city,
        state=record.state,
        is_valid=True,
    )


@router.get("/{routing_number}/validate", response_model=BankRoutingValidation)
def validate_routing_number(
    routing_number: str, db: Session = DbSession
) -> BankRoutingValidation:
    """Validate whether a routing number exists."""
    # Basic format check: must be exactly 9 digits
    if len(routing_number) != 9 or not routing_number.isdigit():
        return BankRoutingValidation(
            routing_number=routing_number,
            is_valid=False,
        )

    record = (
        db.query(BankRoutingNumber)
        .filter(BankRoutingNumber.routing_number == routing_number)
        .first()
    )
    if not record:
        return BankRoutingValidation(
            routing_number=routing_number,
            is_valid=False,
        )
    return BankRoutingValidation(
        routing_number=routing_number,
        is_valid=True,
        bank_name=record.bank_name,
    )
