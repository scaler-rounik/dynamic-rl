"""Pydantic schemas for the Shared by others page."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.schemas._base import UtcModel


class SharedWithMeFileSchema(UtcModel):
    """One row in the Shared by others list."""

    id: str
    file_id: str
    name: str
    content_type: str
    size: int
    sender_id: str
    sender_name: str
    sharing: str
    opened: bool
    shared_at: datetime


class SharedWithMeListResponse(BaseModel):
    items: list[SharedWithMeFileSchema]


class RemoveSharedWithMeResponse(BaseModel):
    """Returned by ``DELETE /api/v1/shared-by-others/{id}``."""

    removed: str
