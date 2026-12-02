"""Pydantic schemas for NamedRange endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NamedRangeBase(BaseModel):
    """Base schema for NamedRange."""

    name: str
    range_ref: str


class NamedRangeCreate(NamedRangeBase):
    """Schema for creating a named range."""

    workbook_id: str
    sheet_id: str | None = None


class NamedRangeUpdate(BaseModel):
    """Schema for updating a named range."""

    name: str | None = None
    range_ref: str | None = None
    sheet_id: str | None = None


class NamedRangeResponse(NamedRangeBase):
    """Schema for named range response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    workbook_id: str
    sheet_id: str | None
    created_at: datetime


class NamedRangeListResponse(BaseModel):
    """Schema for list of named ranges response."""

    named_ranges: list[NamedRangeResponse]
    total: int
