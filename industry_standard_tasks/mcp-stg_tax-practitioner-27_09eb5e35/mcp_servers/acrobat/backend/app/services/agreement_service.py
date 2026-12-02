"""Business logic for the agreements feature."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, selectinload

from app.models.agreement import (
    Agreement,
    AgreementActivity,
    AgreementField,
    AgreementFieldSubmission,
    AgreementRecipient,
)
from app.models.file import UploadedFile
from app.schemas.agreements import (
    AgreementCancel,
    AgreementCreate,
    AgreementDetail,
    AgreementSummary,
    ActivitySchema,
    DraftCreate,
    DraftUpdate,
    FieldSchema,
    RecipientSchema,
    ReminderSend,
)
from app.services.current_user import get_current_user
from app.services.sign_service import issue_token_for_recipient
from app.services.template_service import create_from_agreement_payload


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _agreement_with_relations(
    db: Session, agreement_id: str, sender_id: str
) -> Agreement:
    """Load an agreement with eagerly-fetched relations, scoped to the sender.

    The single-user app still routes every read/write through the active
    sender so that a known agreement id from another account can't leak
    or be mutated. Returns 404 (not 403) on visibility miss so the
    endpoint doesn't reveal which IDs exist.
    """
    row = (
        db.query(Agreement)
        .options(
            selectinload(Agreement.recipients).selectinload(
                AgreementRecipient.sign_token
            ),
            selectinload(Agreement.activity),
            selectinload(Agreement.fields).selectinload(AgreementField.submissions),
        )
        .filter(Agreement.id == agreement_id, Agreement.sender_id == sender_id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Agreement not found.")
    return row


def _to_summary(row: Agreement) -> AgreementSummary:
    completed = sum(1 for r in row.recipients if r.status == "signed")
    is_waiting = (
        row.status == "in_progress"
        and any(
            r.email.lower() == row.sender_email.lower() and r.status == "pending"
            for r in row.recipients
        )
    )
    return AgreementSummary(
        id=row.id,
        name=row.name,
        sent_at=row.sent_at,
        sender_id=row.sender_id,
        sender_name=row.sender_name,
        sender_email=row.sender_email,
        status=row.status,  # type: ignore[arg-type]
        completed_count=completed,
        total_count=len(row.recipients),
        is_waiting_for_you=is_waiting,
    )


def _to_detail(row: Agreement) -> AgreementDetail:
    summary = _to_summary(row)
    return AgreementDetail(
        **summary.model_dump(),
        file_id=row.file_id,
        subject=row.subject,
        message=row.message,
        reminder_frequency=row.reminder_frequency,
        recipients=[
            RecipientSchema(
                id=r.id,
                email=r.email,
                name=r.name,
                status=r.status,  # type: ignore[arg-type]
                role=r.role,  # type: ignore[arg-type]
                position=r.position,
                signed_at=r.signed_at,
                bounced_at=r.bounced_at,
                sign_token=r.sign_token.token if r.sign_token is not None else None,
                signature_value=r.signature_value,
            )
            for r in sorted(row.recipients, key=lambda r: r.position)
        ],
        activity=[
            ActivitySchema(
                id=a.id,
                type=a.type,  # type: ignore[arg-type]
                actor_name=a.actor_name,
                actor_email=a.actor_email,
                target_email=a.target_email,
                message=a.message,
                created_at=a.created_at,
            )
            # Newest first; tie-break on id so events created in the same
            # request (created + sent) keep their causal order in the UI.
            for a in sorted(row.activity, key=lambda a: (a.created_at, a.id), reverse=True)
        ],
        fields=[
            FieldSchema(
                id=f.id,
                recipient_id=f.recipient_id,
                type=f.type,
                label=f.label,
                page_index=f.page_index,
                x=f.x,
                y=f.y,
                w=f.w,
                h=f.h,
                required=f.required,
                value=f.value,
                submitted_value=f.submissions[0].value if f.submissions else None,
            )
            for f in sorted(row.fields, key=lambda f: f.id)
        ],
        cancelled_at=row.cancelled_at,
        completed_at=row.completed_at,
    )


def list_agreements(db: Session) -> list[AgreementSummary]:
    user = get_current_user(db)
    rows = (
        db.query(Agreement)
        .options(selectinload(Agreement.recipients))
        .filter(Agreement.sender_id == user.id)
        .order_by(Agreement.sent_at.desc())
        .all()
    )
    return [_to_summary(row) for row in rows]


def update_field_value(
    db: Session,
    agreement_id: str,
    field_id: int,
    value: str | None,
) -> AgreementDetail:
    """Persist a single field's pre-fill value.

    Scoped to the current sender — looking up by (agreement_id,
    sender_id, field_id) so a known id from another agreement / account
    can't be mutated. 404 on a miss for either lookup so the endpoint
    doesn't reveal existence.
    """
    user = get_current_user(db)
    agreement = _agreement_with_relations(db, agreement_id, user.id)
    field = next((f for f in agreement.fields if f.id == field_id), None)
    if field is None:
        raise HTTPException(status_code=404, detail="Field not found.")
    field.value = value
    agreement.updated_at = _utcnow()
    db.commit()
    return _to_detail(_agreement_with_relations(db, agreement_id, user.id))


def get_latest_draft_for_file(
    db: Session, file_id: str
) -> AgreementDetail | None:
    """Return the most recent draft agreement for a given file id, if any.

    Powers the viewer's fillable-fields overlay: once a sender has saved a
    draft (placing fields, then clicking Save Draft), opening that file in
    normal viewer mode should re-hydrate the placements so the sender can
    fill them in. Returns None when the file has no in-progress draft.
    """
    user = get_current_user(db)
    row = (
        db.query(Agreement)
        .options(
            selectinload(Agreement.recipients).selectinload(
                AgreementRecipient.sign_token
            ),
            selectinload(Agreement.activity),
            selectinload(Agreement.fields),
        )
        .filter(
            Agreement.sender_id == user.id,
            Agreement.file_id == file_id,
            Agreement.status == "draft",
        )
        .order_by(Agreement.sent_at.desc())
        .first()
    )
    return _to_detail(row) if row is not None else None


def get_agreement(db: Session, agreement_id: str) -> AgreementDetail:
    user = get_current_user(db)
    row = _agreement_with_relations(db, agreement_id, user.id)
    return _to_detail(row)


def create_agreement(db: Session, payload: AgreementCreate) -> AgreementDetail:
    user = get_current_user(db)

    # Reject soft-deleted files so an agreement can't be created against a
    # document the user has already removed from Your Documents.
    file_row = (
        db.query(UploadedFile)
        .filter(
            UploadedFile.id == payload.file_id,
            UploadedFile.deleted_at.is_(None),
        )
        .first()
    )
    if file_row is None:
        raise HTTPException(status_code=404, detail="Uploaded file not found.")

    now = _utcnow()
    override_name = (payload.name or "").strip()
    agreement = Agreement(
        id=uuid.uuid4().hex,
        name=override_name or file_row.name,
        file_id=file_row.id,
        sender_id=user.id,
        sender_name=user.name,
        sender_email=user.email,
        subject=payload.subject,
        message=payload.message,
        reminder_frequency=payload.reminder_frequency,
        status="in_progress",
        sent_at=now,
        created_at=now,
        updated_at=now,
    )

    for index, recipient in enumerate(payload.recipients):
        agreement.recipients.append(
            AgreementRecipient(
                email=recipient.email,
                name=recipient.name,
                status="pending",
                role=recipient.role,
                position=index,
            )
        )

    # Activity log: created → sent (one entry per recipient). Stored oldest-first
    # in the DB and re-sorted newest-first when serialized for the UI.
    agreement.activity.append(
        AgreementActivity(
            type="created",
            actor_name=user.name,
            actor_email=user.email,
            message=f"The agreement has been created by {user.name}",
            created_at=now,
        )
    )
    for recipient in payload.recipients:
        agreement.activity.append(
            AgreementActivity(
                type="sent",
                actor_name=user.name,
                actor_email=user.email,
                target_email=recipient.email,
                message=f"The agreement has been sent out to be signed by {recipient.email}",
                created_at=now,
            )
        )

    db.add(agreement)
    # Flush so recipient autoincrement IDs are assigned before we resolve
    # the FE-supplied recipient_index → recipient_id mapping for fields.
    db.flush()

    # Issue one public sign token per recipient. We attach by setting the
    # 1:1 relationship so the unique index on `recipient_id` is honored
    # without a second flush.
    for recipient in agreement.recipients:
        recipient.sign_token = issue_token_for_recipient(recipient, now=now)

    if payload.save_as_template:
        # Persist the template in the same UoW so a downstream field-validation
        # error (below) rolls both the agreement AND the template snapshot back.
        create_from_agreement_payload(
            db,
            user=user,
            payload=payload,
            fallback_name=agreement.name,
            now=now,
        )

    if payload.fields:
        recipient_id_by_index: dict[int, int] = {
            r.position: r.id for r in agreement.recipients
        }
        for field in payload.fields:
            recipient_id: int | None = None
            if field.recipient_index is not None:
                recipient_id = recipient_id_by_index.get(field.recipient_index)
                if recipient_id is None:
                    raise HTTPException(
                        status_code=422,
                        detail=(
                            f"recipient_index {field.recipient_index} is out of range "
                            f"for {len(payload.recipients)} recipient(s)."
                        ),
                    )
            agreement.fields.append(
                AgreementField(
                    recipient_id=recipient_id,
                    type=field.type,
                    label=field.label,
                    page_index=field.page_index,
                    x=field.x,
                    y=field.y,
                    w=field.w,
                    h=field.h,
                    required=field.required,
                    value=field.value,
                    created_at=now,
                )
            )

    db.commit()
    db.refresh(agreement)
    return _to_detail(_agreement_with_relations(db, agreement.id, user.id))


def cancel_agreement(
    db: Session, agreement_id: str, payload: AgreementCancel
) -> AgreementDetail:
    user = get_current_user(db)
    agreement = _agreement_with_relations(db, agreement_id, user.id)

    if agreement.status in {"draft", "canceled", "completed", "declined", "expired"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Agreement is already {agreement.status}.",
        )

    now = _utcnow()
    agreement.status = "canceled"
    agreement.cancelled_at = now
    agreement.updated_at = now

    suffix = f": {payload.reason}" if payload.reason else ""
    agreement.activity.append(
        AgreementActivity(
            type="cancelled",
            actor_name=user.name,
            actor_email=user.email,
            message=(
                f"The agreement has been cancelled by the sender "
                f"{user.name} ({user.email}){suffix}"
            ),
            created_at=now,
        )
    )

    db.commit()
    db.refresh(agreement)
    return _to_detail(_agreement_with_relations(db, agreement.id, user.id))


def _apply_fields_to_agreement(
    db: Session,
    agreement: Agreement,
    fields: list,
    recipient_count: int,
) -> None:
    """Replace all placed fields on the agreement with the supplied list."""
    for existing in list(agreement.fields):
        db.delete(existing)
    db.flush()

    if not fields:
        return

    recipient_id_by_index: dict[int, int] = {
        r.position: r.id for r in agreement.recipients
    }
    now = _utcnow()
    for field in fields:
        recipient_id: int | None = None
        if field.recipient_index is not None:
            recipient_id = recipient_id_by_index.get(field.recipient_index)
            if recipient_id is None and field.recipient_index < recipient_count:
                raise HTTPException(
                    status_code=422,
                    detail=f"recipient_index {field.recipient_index} out of range.",
                )
        agreement.fields.append(
            AgreementField(
                recipient_id=recipient_id,
                type=field.type,
                label=field.label,
                page_index=field.page_index,
                x=field.x,
                y=field.y,
                w=field.w,
                h=field.h,
                required=field.required,
                value=field.value,
                created_at=now,
            )
        )


def create_draft(db: Session, payload: DraftCreate) -> AgreementDetail:
    """Save a partially-completed e-sign flow as a draft agreement."""
    user = get_current_user(db)
    now = _utcnow()

    file_row = None
    if payload.file_id:
        file_row = (
            db.query(UploadedFile)
            .filter(UploadedFile.id == payload.file_id, UploadedFile.deleted_at.is_(None))
            .first()
        )
        if file_row is None:
            raise HTTPException(status_code=404, detail="Uploaded file not found.")

    override_name = (payload.name or "").strip()
    agreement = Agreement(
        id=uuid.uuid4().hex,
        name=override_name or (file_row.name if file_row else "Untitled agreement"),
        file_id=file_row.id if file_row else None,
        sender_id=user.id,
        sender_name=user.name,
        sender_email=user.email,
        subject=payload.subject,
        message=payload.message,
        reminder_frequency=payload.reminder_frequency,
        status="draft",
        sent_at=now,
        created_at=now,
        updated_at=now,
    )

    for index, recipient in enumerate(payload.recipients):
        agreement.recipients.append(
            AgreementRecipient(email=recipient.email, name=recipient.name, status="pending", role=recipient.role, position=index)
        )

    db.add(agreement)
    db.flush()

    _apply_fields_to_agreement(db, agreement, payload.fields, len(payload.recipients))

    db.commit()
    db.refresh(agreement)
    return _to_detail(_agreement_with_relations(db, agreement.id, user.id))


def update_draft(db: Session, agreement_id: str, payload: DraftUpdate) -> AgreementDetail:
    """Partially update a draft agreement with the latest flow state."""
    user = get_current_user(db)
    agreement = _agreement_with_relations(db, agreement_id, user.id)

    if agreement.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft agreements can be updated this way.",
        )

    now = _utcnow()

    if payload.file_id is not None:
        file_row = (
            db.query(UploadedFile)
            .filter(UploadedFile.id == payload.file_id, UploadedFile.deleted_at.is_(None))
            .first()
        )
        if file_row is None:
            raise HTTPException(status_code=404, detail="Uploaded file not found.")
        agreement.file_id = file_row.id
        if not agreement.name or agreement.name == "Untitled agreement":
            agreement.name = file_row.name

    if payload.name is not None:
        stripped = payload.name.strip()
        if stripped:
            agreement.name = stripped

    if payload.subject is not None:
        agreement.subject = payload.subject
    if payload.message is not None:
        agreement.message = payload.message
    if payload.reminder_frequency is not None:
        agreement.reminder_frequency = payload.reminder_frequency

    if payload.recipients is not None:
        for r in list(agreement.recipients):
            db.delete(r)
        db.flush()
        for index, recipient in enumerate(payload.recipients):
            agreement.recipients.append(
                AgreementRecipient(email=recipient.email, name=recipient.name, status="pending", role=recipient.role, position=index)
            )
        db.flush()

    if payload.fields is not None:
        _apply_fields_to_agreement(
            db, agreement, payload.fields, len(agreement.recipients)
        )

    agreement.updated_at = now
    db.commit()
    db.refresh(agreement)
    return _to_detail(_agreement_with_relations(db, agreement.id, user.id))


def delete_draft(db: Session, agreement_id: str) -> None:
    """Hard-delete a draft agreement. Rejects non-draft rows."""
    user = get_current_user(db)
    agreement = _agreement_with_relations(db, agreement_id, user.id)

    if agreement.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft agreements can be deleted this way.",
        )

    db.delete(agreement)
    db.commit()


def send_reminder(
    db: Session, agreement_id: str, payload: ReminderSend
) -> AgreementDetail:
    """Log a reminder activity for the next pending recipient."""
    user = get_current_user(db)
    agreement = _agreement_with_relations(db, agreement_id, user.id)

    if agreement.status != "in_progress":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Reminders can only be sent for in-progress agreements.",
        )

    pending = sorted(
        [r for r in agreement.recipients if r.status == "pending"],
        key=lambda r: r.position,
    )
    if not pending:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No pending recipients to remind.",
        )

    now = _utcnow()
    recipient = pending[0]
    note_suffix = f": {payload.note}" if payload.note else ""
    agreement.activity.append(
        AgreementActivity(
            type="sent",
            actor_name=user.name,
            actor_email=user.email,
            target_email=recipient.email,
            message=f"Reminder sent to {recipient.email}{note_suffix}",
            created_at=now,
        )
    )
    agreement.updated_at = now
    db.commit()
    return _to_detail(_agreement_with_relations(db, agreement.id, user.id))
