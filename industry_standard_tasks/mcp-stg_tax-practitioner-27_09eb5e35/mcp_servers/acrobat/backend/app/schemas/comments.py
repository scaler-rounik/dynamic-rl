"""Pydantic schemas for the comments API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas._base import UtcModel


class CommentCreate(BaseModel):
    """Body for ``POST /api/v1/files/{id}/comments``.

    ``parent_id`` is the root comment of a thread when this body is
    creating a reply; omit (or pass null) for a new top-level comment.
    """

    text: str = Field(..., min_length=1, max_length=4000)
    parent_id: str | None = None


class CommentSchema(UtcModel):
    """A single comment row, denormalized with author display fields so
    the FE doesn't have to look up the User table separately."""

    id: str
    file_id: str
    parent_id: str | None
    author_id: str
    author_name: str
    author_email: str
    text: str
    created_at: datetime


class CommentListResponse(BaseModel):
    """Every comment for a file, flat. The FE groups parents → replies
    by ``parent_id`` so threading happens client-side."""

    items: list[CommentSchema]
