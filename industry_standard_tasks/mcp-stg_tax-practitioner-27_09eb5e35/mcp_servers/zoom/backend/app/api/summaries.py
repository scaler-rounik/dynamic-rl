"""HTTP endpoints for summaries."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.config import settings
from app.schemas.summaries import (
    SummaryDetailRead,
    SummaryListResponse,
    SummarySectionRead,
    SummarySectionUpdate,
)
from app.services import summary_service

router = APIRouter(prefix="/v1/summaries", tags=["summaries"])


@router.get("", response_model=SummaryListResponse)
def list_summaries(
    trash: bool = False,
    search: str = "",
    from_date: str = "",
    to_date: str = "",
    page_size: int = 30,
    db: Session = Depends(get_db),
) -> SummaryListResponse:
    return summary_service.list_summaries(
        db,
        host_id=settings.current_user_id,
        in_trash=trash,
        search=search,
        from_date=from_date,
        to_date=to_date,
        page_size=page_size,
    )


@router.get("/{summary_id}", response_model=SummaryDetailRead)
def get_summary(summary_id: int, db: Session = Depends(get_db)) -> SummaryDetailRead:
    result = summary_service.get_summary(db, summary_id, host_id=settings.current_user_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Summary not found")
    return result


@router.patch(
    "/{summary_id}/sections/{section_id}",
    response_model=SummarySectionRead,
)
def update_summary_section(
    summary_id: int,
    section_id: int,
    payload: SummarySectionUpdate,
    db: Session = Depends(get_db),
) -> SummarySectionRead:
    result = summary_service.update_section(
        db,
        summary_id=summary_id,
        section_id=section_id,
        host_id=settings.current_user_id,
        title=payload.title,
        body=payload.body,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Section not found")
    return result


class TrashBulkRequest(BaseModel):
    ids: list[int]


@router.post("/trash", status_code=status.HTTP_200_OK)
def trash_summaries(payload: TrashBulkRequest, db: Session = Depends(get_db)) -> None:
    summary_service.trash_summaries(db, payload.ids, host_id=settings.current_user_id)


@router.delete("/trash/all", status_code=status.HTTP_200_OK)
def delete_all_trash(db: Session = Depends(get_db)) -> None:
    summary_service.delete_all_trash(db, host_id=settings.current_user_id)


class RestoreBulkRequest(BaseModel):
    ids: list[int]


@router.post("/restore", status_code=status.HTTP_200_OK)
def restore_summaries(payload: RestoreBulkRequest, db: Session = Depends(get_db)) -> None:
    summary_service.restore_summaries(db, payload.ids, host_id=settings.current_user_id)


class DeleteForeverRequest(BaseModel):
    ids: list[int]


@router.post("/delete-forever", status_code=status.HTTP_200_OK)
def delete_forever(payload: DeleteForeverRequest, db: Session = Depends(get_db)) -> None:
    summary_service.delete_forever(db, payload.ids, host_id=settings.current_user_id)
