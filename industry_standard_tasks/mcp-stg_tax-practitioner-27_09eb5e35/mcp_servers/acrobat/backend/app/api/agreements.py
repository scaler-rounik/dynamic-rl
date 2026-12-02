"""Agreement (e-signature) endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.schemas.agreements import (
    AgreementCancel,
    AgreementCreate,
    AgreementDetail,
    AgreementListResponse,
    DraftCreate,
    DraftUpdate,
    FieldValueUpdate,
    ReminderSend,
)
from app.services import agreement_service

router = APIRouter(prefix="/v1/agreements", tags=["agreements"])


@router.get("", response_model=AgreementListResponse)
def list_agreements(db: Session = DbSession) -> AgreementListResponse:
    """All agreements visible to the current user, newest first."""
    return AgreementListResponse(agreements=agreement_service.list_agreements(db))


@router.get("/by-file/{file_id}/draft", response_model=AgreementDetail | None)
def get_draft_for_file(
    file_id: str, db: Session = DbSession
) -> AgreementDetail | None:
    """Return the most recent draft agreement scoped to ``file_id``.

    The viewer's fillable-field overlay pulls this so the placed fields
    re-appear when the sender opens the file in normal view mode after
    saving a draft. ``null`` when no draft exists.
    """
    return agreement_service.get_latest_draft_for_file(db, file_id)


@router.post("", response_model=AgreementDetail, status_code=201)
def create_agreement(
    payload: AgreementCreate, db: Session = DbSession
) -> AgreementDetail:
    """Send a previously uploaded file to one or more recipients for signature."""
    return agreement_service.create_agreement(db, payload)


@router.post("/draft", response_model=AgreementDetail, status_code=201)
def create_draft(
    payload: DraftCreate, db: Session = DbSession
) -> AgreementDetail:
    """Save a partially-completed flow as a draft (status=draft)."""
    return agreement_service.create_draft(db, payload)


@router.put("/{agreement_id}", response_model=AgreementDetail)
def update_draft(
    agreement_id: str, payload: DraftUpdate, db: Session = DbSession
) -> AgreementDetail:
    """Partially update a draft agreement in-place."""
    return agreement_service.update_draft(db, agreement_id, payload)


@router.patch(
    "/{agreement_id}/fields/{field_id}", response_model=AgreementDetail
)
def update_field_value(
    agreement_id: str,
    field_id: int,
    payload: FieldValueUpdate,
    db: Session = DbSession,
) -> AgreementDetail:
    """Persist a single field's typed value (sender-side pre-fill)."""
    return agreement_service.update_field_value(
        db, agreement_id, field_id, payload.value
    )


@router.get("/{agreement_id}", response_model=AgreementDetail)
def get_agreement(agreement_id: str, db: Session = DbSession) -> AgreementDetail:
    return agreement_service.get_agreement(db, agreement_id)


@router.delete("/{agreement_id}", status_code=204, response_model=None)
def delete_draft(
    agreement_id: str, db: Session = DbSession
) -> None:
    """Hard-delete a draft agreement."""
    agreement_service.delete_draft(db, agreement_id)


@router.post("/{agreement_id}/cancel", response_model=AgreementDetail)
def cancel_agreement(
    agreement_id: str,
    payload: AgreementCancel | None = None,
    db: Session = DbSession,
) -> AgreementDetail:
    return agreement_service.cancel_agreement(
        db, agreement_id, payload or AgreementCancel()
    )


@router.post("/{agreement_id}/remind", response_model=AgreementDetail)
def send_reminder(
    agreement_id: str,
    payload: ReminderSend | None = None,
    db: Session = DbSession,
) -> AgreementDetail:
    return agreement_service.send_reminder(
        db, agreement_id, payload or ReminderSend()
    )
