"""Pydantic schemas for Comment endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CommentBase(BaseModel):
    """Base schema for Comment."""

    content: str | None = None
    row_start: int
    col_start: int
    row_end: int | None = None
    col_end: int | None = None
    cell_ref: str | None = None


class CommentCreate(CommentBase):
    """Schema for creating a comment."""

    workbook_id: str
    sheet_id: str
    user_id: int
    parent_comment_id: int | None = None


class CommentUpdate(BaseModel):
    """Schema for updating a comment."""

    content: str | None = None
    row_start: int | None = None
    col_start: int | None = None
    cell_ref: str | None = None


class CommentMentionResponse(BaseModel):
    """Schema for comment mention response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    comment_id: int
    entity_type: str | None
    entity_id: int | None
    meta: str | None


class CommentResponse(CommentBase):
    """Schema for comment response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    workbook_id: str
    sheet_id: str
    user_id: int
    is_resolved: bool = False
    parent_comment_id: int | None = None
    created_at: datetime
    updated_at: datetime
    mentions: list[CommentMentionResponse] = []


class CommentWithRepliesResponse(CommentResponse):
    """Schema for comment with replies."""

    replies: list[CommentResponse] = []


class CommentListResponse(BaseModel):
    """Schema for list of comments response."""

    comments: list[CommentResponse]
    total: int


class CommentMentionCreate(BaseModel):
    """Schema for creating a mention."""

    comment_id: int
    entity_type: str | None = None
    entity_id: int | None = None
    meta: str | None = None
