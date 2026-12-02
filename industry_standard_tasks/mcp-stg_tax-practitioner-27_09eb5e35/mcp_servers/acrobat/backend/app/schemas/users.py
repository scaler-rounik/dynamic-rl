"""Pydantic schemas for the users API."""

from __future__ import annotations

from pydantic import BaseModel


class UserSchema(BaseModel):
    """Public profile of any user."""

    id: str
    name: str
    email: str


class UserListResponse(BaseModel):
    """Listing of users available as collaborators (mention candidates,
    sharing pickers, etc). The current user is excluded from the list
    since it doesn't make sense to @-mention yourself.
    """

    items: list[UserSchema]
