"""Business logic for the public recipient sign portal."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, selectinload

from app.models.agreement import (
    Agreement,
    AgreementActivity,
    AgreementField,
    AgreementFieldSubmission,
    AgreementRecipient,
    RecipientSignToken,
)
from app.models.file import UploadedFile
from app.schemas.sign import (
    FieldSubmissionInput,
    SignCompleteRequest,
    SignDeclineRequest,
    SignViewField,
    SignViewRecipient,
    SignViewSchema,
    SignViewState,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _new_token() -> str:
    """Cryptographically random URL-safe sign token.

    32 bytes = 43 base64url chars after stripping padding — plenty of
    entropy and short enough to fit in a copy-pasted URL.
    """
    return secrets.token_urlsafe(32)


def issue_token_for_recipient(
    recipient: AgreementRecipient, *, now: datetime
) -> RecipientSignToken:
    """Mint and attach a sign token. Caller adds it to the session.

    Used by `agreement_service.create_agreement` while building an agreement
    so the response includes the tokens. Idempotent at the relationship
    level: callers must not invoke twice for the same recipient (the unique
    index on ``recipient_id`` would raise IntegrityError).
    """
    return RecipientSignToken(
        token=_new_token(),
        created_at=now,
    )


def _load_token(db: Session, token: str) -> RecipientSignToken:
    row = (
        db.query(RecipientSignToken)
        .options(
            selectinload(RecipientSignToken.recipient)
            .selectinload(AgreementRecipient.agreement)
            .selectinload(Agreement.fields),
            selectinload(RecipientSignToken.recipient)
            .selectinload(AgreementRecipient.agreement)
            .selectinload(Agreement.recipients),
            selectinload(RecipientSignToken.recipient)
            .selectinload(AgreementRecipient.submissions),
        )
        .filter(RecipientSignToken.token == token)
        .first()
    )
    if row is None:
        # Same-shape 404 for "no such token" and "expired/missing" so a
        # public probe can't enumerate which tokens are still active.
        raise HTTPException(status_code=404, detail="Sign link not found.")
    return row


def _state_from(token_row: RecipientSignToken) -> SignViewState:
    recipient = token_row.recipient
    if recipient.status == "declined":
        return "declined"
    if recipient.status == "signed":
        return "signed"
    return "pending"


def _to_view(db: Session, token_row: RecipientSignToken) -> SignViewSchema:
    recipient = token_row.recipient
    agreement = recipient.agreement

    file_name: str | None = None
    if agreement.file_id is not None:
        file_row = db.get(UploadedFile, agreement.file_id)
        if file_row is not None:
            file_name = file_row.name

    submitted_by_field = {s.field_id: s.value for s in recipient.submissions}

    fields_view: list[SignViewField] = []
    for f in sorted(agreement.fields, key=lambda x: x.id):
        fields_view.append(
            SignViewField(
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
                submitted_value=submitted_by_field.get(f.id),
            )
        )

    others = [
        SignViewRecipient(
            id=r.id,
            email=r.email,
            name=r.name,
            status=r.status,  # type: ignore[arg-type]
            role=r.role,  # type: ignore[arg-type]
            position=r.position,
        )
        for r in sorted(agreement.recipients, key=lambda r: r.position)
        if r.id != recipient.id
    ]

    return SignViewSchema(
        agreement_id=agreement.id,
        agreement_name=agreement.name,
        subject=agreement.subject,
        message=agreement.message,
        sender_name=agreement.sender_name,
        sender_email=agreement.sender_email,
        file_id=agreement.file_id,
        file_name=file_name,
        agreement_status=agreement.status,  # type: ignore[arg-type]
        state=_state_from(token_row),
        expires_at=token_row.expires_at,
        used_at=token_row.used_at,
        recipient=SignViewRecipient(
            id=recipient.id,
            email=recipient.email,
            name=recipient.name,
            status=recipient.status,  # type: ignore[arg-type]
            role=recipient.role,  # type: ignore[arg-type]
            position=recipient.position,
        ),
        other_recipients=others,
        fields=fields_view,
    )


def get_sign_view(db: Session, token: str) -> SignViewSchema:
    """Public read of the sign portal — never mutates state."""
    token_row = _load_token(db, token)
    return _to_view(db, token_row)


def _guard_actionable(token_row: RecipientSignToken) -> None:
    """Reject when the token can't be acted on.

    Cases:
      * already used (signed or declined) — 409 idempotent reject.
      * agreement is in a terminal state (canceled / declined / completed)
        — 409 explaining the agreement-level reason. Avoids the surprise of
        a recipient whose own status is still pending sneaking in a sign
        after the sender canceled.
      * expired token — 410 Gone.
    """
    now = _utcnow()
    if token_row.expires_at is not None and token_row.expires_at < now:
        raise HTTPException(status_code=410, detail="Sign link has expired.")
    if token_row.used_at is not None:
        raise HTTPException(
            status_code=409, detail="This sign link has already been used."
        )
    agreement_status = token_row.recipient.agreement.status
    if agreement_status in {"canceled", "declined", "completed"}:
        raise HTTPException(
            status_code=409,
            detail=f"Agreement is already {agreement_status}.",
        )


def _validate_required_fields(
    fields: list[AgreementField],
    recipient_id: int,
    submissions: list[FieldSubmissionInput],
) -> dict[int, str]:
    """Map field_id → value, after verifying:

      * every submitted field belongs to this agreement and (if assigned)
        targets this recipient.
      * every required field assigned to this recipient is included with a
        non-empty value.
    """
    fields_by_id = {f.id: f for f in fields}
    submitted: dict[int, str] = {}

    for submission in submissions:
        field = fields_by_id.get(submission.field_id)
        if field is None:
            raise HTTPException(
                status_code=422,
                detail=f"Field {submission.field_id} is not on this agreement.",
            )
        if field.recipient_id is not None and field.recipient_id != recipient_id:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Field {submission.field_id} is assigned to a different recipient."
                ),
            )
        submitted[field.id] = submission.value

    for field in fields:
        if not field.required:
            continue
        # Required + unassigned ("anyone-can-fill") fields still have to
        # be filled, by whoever signs first. The recipient currently signing
        # is responsible for any required field assigned to them OR unassigned.
        if field.recipient_id is not None and field.recipient_id != recipient_id:
            continue
        value = submitted.get(field.id, "").strip()
        if not value:
            raise HTTPException(
                status_code=422,
                detail=f"Required field {field.label or field.id!s} is missing a value.",
            )

    return submitted


def _recompute_agreement_status(agreement: Agreement, *, now: datetime) -> bool:
    """Roll up agreement-level status from recipients.

    Returns True when the agreement transitioned to a new terminal state
    (so the caller can emit the right activity event). Rules:

      * any recipient declined → declined
      * else all recipients signed → completed
      * else stays in_progress
    """
    statuses = [r.status for r in agreement.recipients]
    if "declined" in statuses:
        if agreement.status != "declined":
            agreement.status = "declined"
            agreement.updated_at = now
            return True
        return False
    if statuses and all(s == "signed" for s in statuses):
        if agreement.status != "completed":
            agreement.status = "completed"
            agreement.completed_at = now
            agreement.updated_at = now
            return True
    return False


def complete_sign(
    db: Session, token: str, payload: SignCompleteRequest
) -> SignViewSchema:
    token_row = _load_token(db, token)
    _guard_actionable(token_row)

    recipient = token_row.recipient
    agreement = recipient.agreement
    now = _utcnow()

    submitted = _validate_required_fields(
        agreement.fields, recipient.id, payload.submissions
    )

    # Persist submissions. We always insert fresh rows rather than upserting
    # because the recipient can only sign once per agreement (used_at gate).
    for field_id, value in submitted.items():
        db.add(
            AgreementFieldSubmission(
                field_id=field_id,
                recipient_id=recipient.id,
                value=value,
                submitted_at=now,
            )
        )

    recipient.status = "signed"
    recipient.signed_at = now
    if payload.signature_value is not None and payload.signature_value.strip():
        recipient.signature_value = payload.signature_value
    token_row.used_at = now
    agreement.updated_at = now

    db.add(
        AgreementActivity(
            agreement_id=agreement.id,
            type="signed",
            actor_name=recipient.name,
            actor_email=recipient.email,
            target_email=recipient.email,
            message=f"The agreement has been signed by {recipient.email}",
            created_at=now,
        )
    )

    if _recompute_agreement_status(agreement, now=now):
        if agreement.status == "completed":
            db.add(
                AgreementActivity(
                    agreement_id=agreement.id,
                    type="completed",
                    actor_name=agreement.sender_name,
                    actor_email=agreement.sender_email,
                    message="All recipients have signed; the agreement is completed.",
                    created_at=now,
                )
            )

    db.commit()
    db.refresh(token_row)
    return _to_view(db, token_row)


def decline_sign(
    db: Session, token: str, payload: SignDeclineRequest
) -> SignViewSchema:
    token_row = _load_token(db, token)
    _guard_actionable(token_row)

    recipient = token_row.recipient
    agreement = recipient.agreement
    now = _utcnow()

    recipient.status = "declined"
    token_row.used_at = now
    agreement.updated_at = now

    suffix = f": {payload.reason}" if payload.reason else ""
    db.add(
        AgreementActivity(
            agreement_id=agreement.id,
            type="declined",
            actor_name=recipient.name,
            actor_email=recipient.email,
            target_email=recipient.email,
            message=f"The agreement has been declined by {recipient.email}{suffix}",
            created_at=now,
        )
    )

    _recompute_agreement_status(agreement, now=now)

    db.commit()
    db.refresh(token_row)
    return _to_view(db, token_row)
