"""Pydantic schemas for vendor notes endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class VendorNoteCommentCreate(BaseModel):
    """Request body for creating a comment."""

    text: str
    author: str = "Qbo_user"


class VendorNoteCommentResponse(BaseModel):
    """Response schema for a note comment."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    note_id: int
    author: str
    text: str
    created_at: datetime


class VendorNoteCreate(BaseModel):
    """Request body for creating a note."""

    title: str = ""
    body: str = ""
    author: str = "Qbo_user"


class VendorNoteUpdate(BaseModel):
    """Request body for updating a note."""

    title: str | None = None
    body: str | None = None
    starred: bool | None = None


class VendorNoteResponse(BaseModel):
    """Response schema for a vendor note."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    vendor_id: int
    title: str
    body: str
    author: str
    starred: bool
    created_at: datetime
    updated_at: datetime
    comments: list[VendorNoteCommentResponse] = []


class VendorNoteListResponse(BaseModel):
    """Response schema for listing vendor notes."""

    notes: list[VendorNoteResponse]
    total: int
