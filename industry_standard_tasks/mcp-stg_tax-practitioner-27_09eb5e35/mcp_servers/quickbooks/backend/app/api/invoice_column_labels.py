"""Invoice column labels API routes."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.invoice_column_label import InvoiceColumnLabel
from app.schemas.invoice_column_label import (
    InvoiceColumnLabelResponse,
    InvoiceColumnLabelUpdate,
)

router = APIRouter(prefix="/invoice-column-labels", tags=["invoice-column-labels"])

DEFAULT_COMPANY_ID = 1


def _get_or_create(db: Session) -> InvoiceColumnLabel:
    label = (
        db.query(InvoiceColumnLabel)
        .filter(InvoiceColumnLabel.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not label:
        label = InvoiceColumnLabel(company_id=DEFAULT_COMPANY_ID)
        db.add(label)
        db.commit()
        db.refresh(label)
    return label


def _to_response(label: InvoiceColumnLabel) -> InvoiceColumnLabelResponse:
    return InvoiceColumnLabelResponse(
        service_date=label.service_date,
        product_service=label.product_service,
        sku=label.sku,
        description=label.description,
        qty=label.qty,
        rate=label.rate,
        amount=label.amount,
    )


@router.get("", response_model=InvoiceColumnLabelResponse)
def get_column_labels(db: Session = DbSession) -> InvoiceColumnLabelResponse:
    """Get invoice column labels for the current company."""
    label = _get_or_create(db)
    return _to_response(label)


@router.patch("", response_model=InvoiceColumnLabelResponse)
def update_column_labels(
    payload: InvoiceColumnLabelUpdate, db: Session = DbSession
) -> InvoiceColumnLabelResponse:
    """Update invoice column labels for the current company."""
    label = _get_or_create(db)
    update_data = payload.model_dump(exclude_unset=True)
    empty_fields = [k for k, v in update_data.items() if isinstance(v, str) and v.strip() == ""]
    if empty_fields:
        raise HTTPException(status_code=422, detail=f"Labels cannot be empty: {', '.join(empty_fields)}")
    for field, value in update_data.items():
        setattr(label, field, value)
    db.commit()
    db.refresh(label)
    return _to_response(label)
