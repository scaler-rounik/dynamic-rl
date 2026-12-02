"""Pydantic schemas for the agreement-templates API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas._base import UtcModel


class TemplateFieldCreate(BaseModel):
    """Field placement saved on a template.

    Mirrors `FieldCreate` from agreements with two differences: there is no
    concrete recipient at template-author time (only an ordinal index that
    identifies the signer "slot"), and recipient_index is freely nullable
    for unassigned fields.
    """

    type: str = Field(..., max_length=64)
    label: str = Field(default="", max_length=255)
    recipient_index: int | None = Field(default=None, ge=0)
    page_index: int = Field(default=1, ge=1)
    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)
    w: float = Field(..., gt=0.0, le=1.0)
    h: float = Field(..., gt=0.0, le=1.0)
    required: bool = False


class TemplateFieldSchema(BaseModel):
    """Persisted template-field returned with a template."""

    id: int
    type: str
    label: str
    recipient_index: int | None
    page_index: int
    x: float
    y: float
    w: float
    h: float
    required: bool


class TemplateCreate(BaseModel):
    """Request body for `POST /v1/templates`."""

    name: str = Field(..., min_length=1, max_length=512)
    subject: str = ""
    message: str = ""
    reminder_frequency: str = Field(default="None", max_length=64)
    # Optional source file. Stored when present so the template can carry the
    # original document; `None` means the user must pick a file at use-time.
    file_id: str | None = None
    fields: list[TemplateFieldCreate] = Field(default_factory=list)


class TemplateSchema(UtcModel):
    """Persisted template, including its field placements."""

    id: str
    name: str
    subject: str
    message: str
    reminder_frequency: str
    file_id: str | None
    fields: list[TemplateFieldSchema]
    created_at: datetime
    updated_at: datetime


class TemplateListResponse(BaseModel):
    templates: list[TemplateSchema]
