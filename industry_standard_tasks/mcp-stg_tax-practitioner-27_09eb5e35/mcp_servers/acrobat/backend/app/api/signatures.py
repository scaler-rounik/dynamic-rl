"""CRUD endpoints for the Fill-and-Sign signature library."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models import Signature
from app.schemas.signatures import (
    SignatureCreate,
    SignatureListResponse,
    SignatureSchema,
)
from app.services.current_user import get_current_user_id


router = APIRouter(prefix="/v1", tags=["signatures"])


def _to_schema(row: Signature) -> SignatureSchema:
    return SignatureSchema(
        id=row.id,
        kind=row.kind,  # type: ignore[arg-type]
        source=row.source,  # type: ignore[arg-type]
        text=row.text,
        font_family=row.font_family,
        image_data=row.image_data,
        created_at=row.created_at,
    )


@router.get("/signatures", response_model=SignatureListResponse)
def list_signatures(db: Session = DbSession) -> SignatureListResponse:
    rows = (
        db.query(Signature)
        .filter(Signature.user_id == get_current_user_id())
        .order_by(Signature.created_at.desc())
        .all()
    )
    return SignatureListResponse(items=[_to_schema(r) for r in rows])


@router.post("/signatures", response_model=SignatureSchema)
def create_signature(
    body: SignatureCreate,
    db: Session = DbSession,
) -> SignatureSchema:
    if body.source == "type" and not (body.text and body.font_family):
        raise HTTPException(
            status_code=400,
            detail="text and font_family are required for source='type'",
        )
    if body.source in {"draw", "image"} and not body.image_data:
        raise HTTPException(
            status_code=400,
            detail="image_data is required for source='draw' or 'image'",
        )

    row = Signature(
        id=str(uuid.uuid4()),
        user_id=get_current_user_id(),
        kind=body.kind,
        source=body.source,
        text=body.text,
        font_family=body.font_family,
        image_data=body.image_data,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_schema(row)


@router.delete("/signatures/{signature_id}")
def delete_signature(signature_id: str, db: Session = DbSession) -> Response:
    row = (
        db.query(Signature)
        .filter(
            Signature.user_id == get_current_user_id(),
            Signature.id == signature_id,
        )
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Signature not found")
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
