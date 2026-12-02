"""Pydantic schemas for Bookmark API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class BookmarkBase(BaseModel):
    """Base bookmark schema."""

    document_id: int
    name: str | None = None
    target_data: str | None = None


class BookmarkCreate(BookmarkBase):
    """Schema for creating a new bookmark."""

    pass


class BookmarkUpdate(BaseModel):
    """Schema for updating a bookmark."""

    name: str | None = None
    target_data: str | None = None


class BookmarkResponse(BookmarkBase):
    """Schema for bookmark response."""

    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class BookmarkListResponse(BaseModel):
    """Schema for list of bookmarks."""

    bookmarks: list[BookmarkResponse]
    total: int
