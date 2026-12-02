"""Pydantic schemas for the Welcome screen (profile + recent + curated)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas._base import UtcModel


RecentKind = Literal[
    "pdf",
    "pdf_space",
    "zip",
    "doc",
    "image",
    "agreement",
    "other",
]


class ProfileResponse(BaseModel):
    """The authenticated user as the Welcome greeting needs it."""

    id: str
    name: str
    email: str
    first_name: str
    avatar_initial: str = Field(..., min_length=1, max_length=2)


class RecentItemSchema(UtcModel):
    id: str
    name: str
    kind: RecentKind
    # Null for agreement rows — agreements don't carry a "Only you/Shared"
    # label in the Recent table; the FE renders "—" for those cells.
    sharing: str | None = None
    size_bytes: int | None = None
    opened_at: datetime
    starred: bool = False
    file_path: str | None = None
    # Populated only for ``kind == "agreement"``: drives the
    # "AGREEMENT • X of Y completed" subtitle in the Recent table.
    completed_count: int | None = None
    total_count: int | None = None


class RecentListResponse(BaseModel):
    items: list[RecentItemSchema]


class ClearRecentResponse(BaseModel):
    cleared: int


class StarUpdateRequest(BaseModel):
    starred: bool


class SharingUpdateRequest(BaseModel):
    sharing: str


class SharedByYouCreateRequest(BaseModel):
    id: str
    name: str
    kind: RecentKind = "pdf"
    file_path: str | None = None
    size_bytes: int | None = None


class CuratedSpaceSchema(BaseModel):
    id: str
    title: str
    description: str
    cover_image: str
    file_count: int


class CuratedSpaceListResponse(BaseModel):
    spaces: list[CuratedSpaceSchema]
