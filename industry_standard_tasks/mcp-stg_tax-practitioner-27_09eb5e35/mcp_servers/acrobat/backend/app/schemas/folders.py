"""Pydantic schemas for the folders API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas._base import UtcModel


def _non_blank(value: str) -> str:
    """Reject names that are empty or whitespace-only.

    Pydantic's ``min_length=1`` only counts characters, so a string like
    ``"  "`` slips through. Folders need a real label or the breadcrumb
    breaks, so we strip and require non-empty.
    """
    stripped = value.strip()
    if not stripped:
        raise ValueError("name cannot be blank.")
    return stripped


class FolderCreate(BaseModel):
    """Request body for `POST /api/folders`."""

    name: str = Field(..., min_length=1, max_length=255)
    parent_id: str | None = None

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return _non_blank(value)


class FolderUpdate(BaseModel):
    """Request body for `PATCH /api/folders/{id}`.

    Both fields are optional so the caller can rename, move, or both with
    a single request. Sending neither is a no-op (returns the row unchanged).
    """

    name: str | None = Field(default=None, min_length=1, max_length=255)
    # If `parent_id` is present in the JSON we move (None = root); if it's
    # omitted entirely the service skips the move (uses model_fields_set).
    parent_id: str | None = None

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _non_blank(value)


class FolderSchema(UtcModel):
    id: str
    user_id: str
    name: str
    parent_id: str | None
    created_at: datetime
    updated_at: datetime


class FolderListResponse(BaseModel):
    folders: list[FolderSchema]
