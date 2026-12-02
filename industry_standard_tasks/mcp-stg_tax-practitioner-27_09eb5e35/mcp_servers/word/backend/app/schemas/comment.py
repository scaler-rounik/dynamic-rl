"""Pydantic schemas for Comment API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class CommentBase(BaseModel):
    """Base comment schema."""

    document_id: int
    user_id: int
    content: str | None = None
    position_data: str | None = None
    block_id: int | None = None
    parent_comment_id: int | None = None


class CommentCreate(CommentBase):
    """Schema for creating a new comment."""

    mentioned_user_ids: list[int] = []  # List of user IDs to mention


class CommentUpdate(BaseModel):
    """Schema for updating a comment."""

    content: str | None = None
    position_data: str | None = None
    is_resolved: bool | None = None


class MentionedUserInfo(BaseModel):
    """User information for mentions."""

    id: int
    name: str
    email: str
    avatar_url: str | None = None

    class Config:
        from_attributes = True


class CommentMentionResponse(BaseModel):
    """Schema for comment mention with user details."""

    id: int
    entity_type: str | None = None
    entity_id: int | None = None
    user: MentionedUserInfo | None = None  # User details if entity_type is 'user'

    class Config:
        from_attributes = True


class CommentResponse(CommentBase):
    """Schema for comment response."""

    id: int
    is_resolved: bool
    created_at: datetime
    updated_at: datetime
    document_version_id: int | None = None
    mentions: list[CommentMentionResponse] = []

    class Config:
        from_attributes = True


class CommentListResponse(BaseModel):
    """Schema for list of comments."""

    comments: list[CommentResponse]
    total: int


class CommentWithRepliesResponse(CommentResponse):
    """Schema for comment with replies."""

    replies: list[CommentResponse] = []


class CommentShareResponse(BaseModel):
    """Schema for comment share link."""

    url: str
