"""Pydantic schemas for DocumentShare API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class UserBasicInfo(BaseModel):
    """Basic user information for shares."""

    id: int
    name: str | None
    email: str
    avatar_url: str | None

    class Config:
        from_attributes = True


class DocumentShareBase(BaseModel):
    """Base document share schema."""

    document_id: int
    shared_with_user_id: int
    permission: str | None = "view"


class DocumentShareCreate(DocumentShareBase):
    """Schema for creating a new document share."""

    shared_by: int | None = None


class DocumentShareUpdate(BaseModel):
    """Schema for updating a document share."""

    permission: str | None = None


class DocumentShareResponse(DocumentShareBase):
    """Schema for document share response."""

    id: int
    shared_by: int | None = None
    shared_at: datetime

    class Config:
        from_attributes = True


class DocumentShareWithUserResponse(DocumentShareResponse):
    """Schema for document share response with user data."""

    shared_with_user: UserBasicInfo

    class Config:
        from_attributes = True


class DocumentShareListResponse(BaseModel):
    """Schema for list of document shares."""

    shares: list[DocumentShareResponse]
    total: int


class DocumentShareWithUserListResponse(BaseModel):
    """Schema for list of document shares with user data."""

    shares: list[DocumentShareWithUserResponse]
    total: int
