"""Pydantic schemas for Document Link API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class DocumentLinkBase(BaseModel):
    """Base document link schema."""

    document_id: int
    permission: str | None = "view"  # view, edit, comment


class DocumentLinkCreate(DocumentLinkBase):
    """Schema for creating a new document link."""

    created_by: int
    expires_at: datetime | None = None


class DocumentLinkResponse(DocumentLinkBase):
    """Schema for document link response."""

    id: int
    link_token: str
    is_active: bool
    expires_at: datetime | None = None
    created_by: int
    created_at: datetime
    access_count: int

    # MS Word-style encoded IDs
    encoded_folder_id: str | None = None
    encoded_document_id: str | None = None

    class Config:
        from_attributes = True


class DocumentLinkListResponse(BaseModel):
    """Schema for list of document links."""

    links: list[DocumentLinkResponse]
    total: int


class DocumentLinkPublicResponse(BaseModel):
    """Public response for accessing a document via link (doesn't expose internal details)."""

    document_id: int
    permission: str
    is_valid: bool
    message: str | None = None
