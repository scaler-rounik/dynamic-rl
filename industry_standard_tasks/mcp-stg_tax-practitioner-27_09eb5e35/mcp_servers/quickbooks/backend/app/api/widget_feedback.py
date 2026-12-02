"""Widget feedback API routes."""

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.company import Company
from app.models.widget_feedback import WidgetFeedback
from app.schemas.widget_feedback import (
    WidgetFeedbackCreate,
    WidgetFeedbackList,
    WidgetFeedbackRecord,
    WidgetFeedbackResponse,
)

router = APIRouter(prefix="/widget-feedback", tags=["widget-feedback"])

DEFAULT_COMPANY_ID = 1


def _assert_company(db: Session) -> None:
    if not db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first():
        raise HTTPException(status_code=404, detail="Company not found")


@router.get("", response_model=WidgetFeedbackList)
def list_widget_feedback(
    db: Session = DbSession,
    widget: str | None = Query(default=None, description="Filter to one widget key"),
) -> WidgetFeedbackList:
    """List submitted widget feedback, newest first."""
    query = db.query(WidgetFeedback).filter(WidgetFeedback.company_id == DEFAULT_COMPANY_ID)
    if widget:
        query = query.filter(WidgetFeedback.widget == widget)
    rows = query.order_by(WidgetFeedback.created_at.desc(), WidgetFeedback.id.desc()).all()
    return WidgetFeedbackList(
        feedback=[WidgetFeedbackRecord.model_validate(row) for row in rows],
        total=len(rows),
    )


@router.post("", response_model=WidgetFeedbackResponse, status_code=201)
def create_widget_feedback(
    payload: WidgetFeedbackCreate, db: Session = DbSession
) -> WidgetFeedbackResponse:
    """Record a thumbs up/down and optional comment for a dashboard widget."""
    _assert_company(db)

    # Counted before the insert so the first-ever submission reports True.
    prior_count = (
        db.query(WidgetFeedback)
        .filter(
            WidgetFeedback.company_id == DEFAULT_COMPANY_ID,
            WidgetFeedback.widget == payload.widget,
        )
        .count()
    )

    comment = (payload.comment or "").strip() or None
    entry = WidgetFeedback(
        company_id=DEFAULT_COMPANY_ID,
        widget=payload.widget,
        rating=payload.rating,
        comment=comment,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)

    return WidgetFeedbackResponse(
        id=entry.id,
        widget=entry.widget,
        rating=payload.rating,
        comment=entry.comment,
        created_at=entry.created_at,
        is_first_submission=prior_count == 0,
    )
