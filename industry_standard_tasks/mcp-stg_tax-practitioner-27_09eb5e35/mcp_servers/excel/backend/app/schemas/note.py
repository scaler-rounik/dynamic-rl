"""Pydantic schemas for Note endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class NoteBase(BaseModel):
    """Base schema for Note."""

    content: str = Field(..., description="Note text content")
    row: int = Field(..., ge=0, description="0-indexed row number")
    col: int = Field(..., ge=0, description="0-indexed column number")
    cell_ref: str | None = Field(None, description="Cell reference in A1 notation")


class NoteCreate(NoteBase):
    """Schema for creating or upserting a note."""

    workbook_id: str = Field(..., description="Workbook ID")
    sheet_id: str = Field(..., description="Sheet ID")
    user_id: int = Field(..., description="User ID of the note author")


class NoteUpdate(BaseModel):
    """Schema for updating a note."""

    content: str | None = Field(None, description="Updated note content")


class NoteResponse(NoteBase):
    """Schema for note response."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Note ID")
    workbook_id: str = Field(..., description="Workbook ID")
    sheet_id: str = Field(..., description="Sheet ID")
    user_id: int = Field(..., description="User ID of the note author")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class NoteListResponse(BaseModel):
    """Schema for list of notes response."""

    notes: list[NoteResponse] = Field(..., description="List of notes")
    total: int = Field(..., description="Total number of notes")
