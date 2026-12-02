"""Pydantic schemas for customer notes endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CustomerNoteCommentCreate(BaseModel):
    """Request body for creating a comment."""

    text: str
    author: str = "Qbo_user"


class CustomerNoteCommentResponse(BaseModel):
    """Response schema for a note comment."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    note_id: int
    author: str
    text: str
    created_at: datetime


class CustomerNoteCreate(BaseModel):
    """Request body for creating a note."""

    title: str = ""
    body: str = ""
    author: str = "Qbo_user"


class CustomerNoteUpdate(BaseModel):
    """Request body for updating a note."""

    title: str | None = None
    body: str | None = None
    starred: bool | None = None


class CustomerNoteResponse(BaseModel):
    """Response schema for a customer note."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int
    title: str
    body: str
    author: str
    starred: bool
    created_at: datetime
    updated_at: datetime
    comments: list[CustomerNoteCommentResponse] = []


class CustomerNoteListResponse(BaseModel):
    """Response schema for listing customer notes."""

    notes: list[CustomerNoteResponse]
    total: int
