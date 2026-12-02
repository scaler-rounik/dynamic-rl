"""Pydantic schemas for the summaries API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    topic: str
    meeting_uuid: str | None
    host_email: str
    created_at: datetime
    in_trash: int
    trashed_at: datetime | None


class SummaryListResponse(BaseModel):
    summaries: list[SummaryRead]
    total_records: int
    page_size: int
    next_page_token: str | None


class SummarySectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    section_type: str
    title: str | None
    body: str | None
    order_index: int


class SummaryDetailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    topic: str
    meeting_uuid: str | None
    host_email: str
    host_display_name: str
    template: str
    started_at: datetime | None
    duration_seconds: int | None
    created_at: datetime
    updated_at: datetime
    in_trash: int
    sections: list[SummarySectionRead]


class SummarySectionUpdate(BaseModel):
    title: str | None = None
    body: str | None = None
