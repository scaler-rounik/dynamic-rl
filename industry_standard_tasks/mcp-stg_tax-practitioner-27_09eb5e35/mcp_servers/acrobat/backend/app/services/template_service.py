"""Business logic for the agreement-templates feature."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session, selectinload

from app.models.file import UploadedFile
from app.models.template import AgreementTemplate, AgreementTemplateField
from app.models.user import User
from app.schemas.agreements import AgreementCreate
from app.schemas.templates import (
    TemplateCreate,
    TemplateFieldSchema,
    TemplateSchema,
)
from app.services.current_user import get_current_user


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _scoped(db: Session, template_id: str, user_id: str) -> AgreementTemplate:
    """Load a template scoped to its owner.

    Returns 404 (not 403) on visibility miss so we don't leak which IDs exist
    across users — same convention as `agreement_service`.
    """
    row = (
        db.query(AgreementTemplate)
        .options(selectinload(AgreementTemplate.fields))
        .filter(
            AgreementTemplate.id == template_id,
            AgreementTemplate.user_id == user_id,
        )
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Template not found.")
    return row


def _to_schema(row: AgreementTemplate) -> TemplateSchema:
    return TemplateSchema(
        id=row.id,
        name=row.name,
        subject=row.subject,
        message=row.message,
        reminder_frequency=row.reminder_frequency,
        file_id=row.file_id,
        fields=[
            TemplateFieldSchema(
                id=f.id,
                type=f.type,
                label=f.label,
                recipient_index=f.recipient_index,
                page_index=f.page_index,
                x=f.x,
                y=f.y,
                w=f.w,
                h=f.h,
                required=f.required,
            )
            for f in sorted(row.fields, key=lambda f: f.id)
        ],
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def list_templates(db: Session) -> list[TemplateSchema]:
    user = get_current_user(db)
    rows = (
        db.query(AgreementTemplate)
        .options(selectinload(AgreementTemplate.fields))
        .filter(AgreementTemplate.user_id == user.id)
        .order_by(AgreementTemplate.updated_at.desc())
        .all()
    )
    return [_to_schema(row) for row in rows]


def create_template(db: Session, payload: TemplateCreate) -> TemplateSchema:
    user = get_current_user(db)

    if payload.file_id is not None:
        # Validate file exists and isn't soft-deleted; the FK is SET NULL on
        # hard delete so this query is the only safety net at create time.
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
    template = AgreementTemplate(
        id=uuid.uuid4().hex,
        user_id=user.id,
        name=payload.name.strip() or "Untitled template",
        subject=payload.subject,
        message=payload.message,
        reminder_frequency=payload.reminder_frequency,
        file_id=payload.file_id,
        created_at=now,
        updated_at=now,
    )
    for field in payload.fields:
        template.fields.append(
            AgreementTemplateField(
                recipient_index=field.recipient_index,
                type=field.type,
                label=field.label,
                page_index=field.page_index,
                x=field.x,
                y=field.y,
                w=field.w,
                h=field.h,
                required=field.required,
                created_at=now,
            )
        )

    db.add(template)
    db.commit()
    db.refresh(template)
    return _to_schema(_scoped(db, template.id, user.id))


def delete_template(db: Session, template_id: str) -> None:
    user = get_current_user(db)
    row = _scoped(db, template_id, user.id)
    db.delete(row)
    db.commit()


def create_from_agreement_payload(
    db: Session,
    *,
    user: User,
    payload: AgreementCreate,
    fallback_name: str,
    now: datetime,
) -> AgreementTemplate:
    """Internal helper: spawn a template snapshot from an agreement create.

    Called by `agreement_service.create_agreement` when ``save_as_template``
    is true. We avoid going through `create_template` so the template is
    persisted in the same UoW as the agreement (single commit, atomic).
    """
    template_name = (payload.template_name or fallback_name).strip() or fallback_name
    template = AgreementTemplate(
        id=uuid.uuid4().hex,
        user_id=user.id,
        name=template_name,
        subject=payload.subject,
        message=payload.message,
        reminder_frequency=payload.reminder_frequency,
        file_id=payload.file_id,
        created_at=now,
        updated_at=now,
    )
    for field in payload.fields:
        template.fields.append(
            AgreementTemplateField(
                recipient_index=field.recipient_index,
                type=field.type,
                label=field.label,
                page_index=field.page_index,
                x=field.x,
                y=field.y,
                w=field.w,
                h=field.h,
                required=field.required,
                created_at=now,
            )
        )
    db.add(template)
    return template
