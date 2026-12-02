"""HTTP endpoints for meeting templates."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.config import settings
from app.schemas.meeting import MeetingTemplateCreate, MeetingTemplateRead
from app.services import meeting_template_service

router = APIRouter(prefix="/v1/meeting-templates", tags=["meeting-templates"])


@router.get("", response_model=list[MeetingTemplateRead])
def list_meeting_templates(db: Session = Depends(get_db)) -> list[MeetingTemplateRead]:
    return meeting_template_service.list_templates(db, user_id=settings.current_user_id)


@router.post("", response_model=MeetingTemplateRead, status_code=status.HTTP_201_CREATED)
def create_meeting_template(
    payload: MeetingTemplateCreate, db: Session = Depends(get_db)
) -> MeetingTemplateRead:
    return meeting_template_service.create_template(
        db,
        user_id=settings.current_user_id,
        name=payload.name,
        meeting_id=payload.meeting_id,
    )


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_meeting_template(
    template_id: int, db: Session = Depends(get_db)
) -> Response:
    deleted = meeting_template_service.delete_template(
        db, user_id=settings.current_user_id, template_id=template_id
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Template not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
