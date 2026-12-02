"""Pydantic schemas for Workbook endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.sheet import SheetResponse


class WorkbookBase(BaseModel):
    """Base schema for Workbook."""

    title: str | None = "Untitled Spreadsheet"
    folder_id: int | None = None
    metadata_json: str | None = None


class WorkbookCreate(WorkbookBase):
    """Schema for creating a workbook."""

    owner_id: int


class WorkbookUpdate(BaseModel):
    """Schema for updating a workbook."""

    title: str | None = None
    folder_id: int | None = None
    active_sheet_id: str | None = None
    metadata_json: str | None = None


class WorkbookResponse(BaseModel):
    """Schema for workbook response."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str | None
    owner_id: int
    folder_id: int | None
    active_sheet_id: str | None
    metadata_json: str | None = None
    is_deleted: bool = False
    created_at: datetime
    updated_at: datetime
    last_accessed_at: datetime | None = None
    folder_name: str | None = None
    owner_name: str | None = None


class WorkbookWithSheetsResponse(WorkbookResponse):
    """Schema for workbook with sheets."""

    sheets: list[SheetResponse] = []


class WorkbookListResponse(BaseModel):
    """Schema for list of workbooks response."""

    workbooks: list[WorkbookResponse]
    total: int
    has_more: bool = False
