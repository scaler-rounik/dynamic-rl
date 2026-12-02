"""Agreement-template endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Response, status
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.schemas.templates import (
    TemplateCreate,
    TemplateListResponse,
    TemplateSchema,
)
from app.services import template_service

router = APIRouter(prefix="/v1/templates", tags=["templates"])


@router.get("", response_model=TemplateListResponse)
def list_templates(db: Session = DbSession) -> TemplateListResponse:
    """All templates owned by the current user, most-recently-updated first."""
    return TemplateListResponse(templates=template_service.list_templates(db))


@router.post("", response_model=TemplateSchema, status_code=status.HTTP_201_CREATED)
def create_template(
    payload: TemplateCreate, db: Session = DbSession
) -> TemplateSchema:
    return template_service.create_template(db, payload)


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(template_id: str, db: Session = DbSession) -> Response:
    template_service.delete_template(db, template_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
