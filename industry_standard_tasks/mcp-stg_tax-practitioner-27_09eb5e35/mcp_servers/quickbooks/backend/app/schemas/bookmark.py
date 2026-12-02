"""Bookmark schemas."""

from datetime import datetime

from pydantic import BaseModel


class BookmarkCreate(BaseModel):
    label: str
    href: str


class BookmarkResponse(BaseModel):
    id: int
    label: str
    href: str
    created_at: datetime

    model_config = {"from_attributes": True}


class BookmarkList(BaseModel):
    bookmarks: list[BookmarkResponse]
    total: int
