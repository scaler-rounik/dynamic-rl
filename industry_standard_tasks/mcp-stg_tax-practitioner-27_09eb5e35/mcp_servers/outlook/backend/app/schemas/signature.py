"""Pydantic schemas for Signature API."""

from datetime import datetime

from pydantic import BaseModel, Field


class SignatureCreate(BaseModel):
    """Schema for creating a new signature."""

    name: str = Field(..., min_length=1, max_length=320)
    content_html: str = Field(default="")
    is_default_new: bool = Field(default=False)
    is_default_reply: bool = Field(default=False)


class SignatureUpdate(BaseModel):
    """Schema for updating an existing signature."""

    name: str | None = Field(default=None, min_length=1, max_length=320)
    content_html: str | None = Field(default=None)
    is_default_new: bool | None = Field(default=None)
    is_default_reply: bool | None = Field(default=None)


class SignatureResponse(BaseModel):
    """Schema for signature response."""

    id: int
    name: str
    content_html: str
    is_default_new: bool
    is_default_reply: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
