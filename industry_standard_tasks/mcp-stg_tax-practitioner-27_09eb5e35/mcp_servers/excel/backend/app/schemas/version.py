"""Pydantic schemas for Version endpoints."""

from datetime import datetime, timezone
from typing import Annotated

from pydantic import BaseModel, ConfigDict, PlainSerializer


def _serialize_utc(dt: datetime) -> str:
    """Serialize a naive datetime as UTC ISO string with trailing Z."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


UTCDateTime = Annotated[datetime, PlainSerializer(_serialize_utc)]


# Workbook Version schemas
class WorkbookVersionBase(BaseModel):
    """Base schema for WorkbookVersion."""

    description: str | None = None
    is_auto_save: bool = False


class WorkbookVersionCreate(WorkbookVersionBase):
    """Schema for creating a version."""

    workbook_id: str
    created_by: int | None = None


class WorkbookVersionResponse(WorkbookVersionBase):
    """Schema for version response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    workbook_id: str
    version_number: int | None
    created_by: int | None
    created_at: UTCDateTime
    metadata_snapshot: str | None = None


class WorkbookVersionListResponse(BaseModel):
    """Schema for list of versions response."""

    versions: list[WorkbookVersionResponse]
    total: int


# Cell Version schemas
class CellVersionResponse(BaseModel):
    """Schema for cell version response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    cell_id: int | None = None
    sheet_id: str
    row: int
    col: int
    value: str | None
    formula: str | None
    content_hash: str | None
    change_type: str | None
    created_at: UTCDateTime


class CellVersionListResponse(BaseModel):
    """Schema for list of cell versions response."""

    versions: list[CellVersionResponse]
    total: int
