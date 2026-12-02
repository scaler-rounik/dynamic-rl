"""Pydantic schemas for DocumentVersion API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class DocumentVersionBase(BaseModel):
    """Base document version schema."""

    document_id: int
    version_number: int | None = None
    description: str | None = None
    is_auto_save: bool | None = False
    metadata_snapshot: str | None = None


class DocumentVersionCreate(DocumentVersionBase):
    """Schema for creating a new document version."""

    created_by: int | None = None


class DocumentVersionResponse(DocumentVersionBase):
    """Schema for document version response."""

    id: int
    created_by: int | None = None
    created_at: datetime

    class Config:
        from_attributes = True


class DocumentVersionListResponse(BaseModel):
    """Schema for list of document versions."""

    versions: list[DocumentVersionResponse]
    total: int
