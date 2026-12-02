"""Pydantic schemas for User API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class UserBase(BaseModel):
    """Base user schema with common fields."""

    email: EmailStr = Field(
        ...,
        description="User's email address. Must be unique across all users.",
        examples=["john.doe@example.com"],
    )
    name: str | None = Field(
        None,
        description="User's display name. Used in comments, mentions, and document ownership.",
        min_length=1,
        max_length=255,
        examples=["John Doe"],
    )
    avatar_url: str | None = Field(
        None,
        description="URL to user's avatar image. Can be an external URL or internal path.",
        examples=["https://example.com/avatars/john.png"],
    )


class UserCreate(UserBase):
    """Schema for creating a new user.

    If a soft-deleted user with the same email exists, that user will be
    restored and updated instead of creating a duplicate.
    """

    password: str | None = Field(
        None,
        description="User's password. Will be hashed using bcrypt before storage. "
        "If not provided, user cannot log in via password authentication.",
        min_length=8,
        max_length=72,
        examples=["securePassword123!"],
    )


class UserUpdate(BaseModel):
    """Schema for updating user information.

    All fields are optional - only provided fields will be updated.
    """

    email: EmailStr | None = Field(
        None,
        description="New email address. Must be unique across all users.",
        examples=["new.email@example.com"],
    )
    name: str | None = Field(
        None,
        description="New display name.",
        min_length=1,
        max_length=255,
        examples=["Jane Doe"],
    )
    avatar_url: str | None = Field(
        None,
        description="New avatar URL.",
        examples=["https://example.com/avatars/jane.png"],
    )
    password: str | None = Field(
        None,
        description="New password. Will be hashed before storage.",
        min_length=8,
        max_length=72,
    )


class UserResponse(BaseModel):
    """Schema for user response. Excludes sensitive fields like password_hash."""

    id: int = Field(
        ...,
        description="Unique user identifier.",
        examples=[1],
    )
    email: str = Field(
        ...,
        description="User's email address.",
        examples=["john.doe@example.com"],
    )
    name: str | None = Field(
        None,
        description="User's display name.",
        examples=["John Doe"],
    )
    avatar_url: str | None = Field(
        None,
        description="URL to user's avatar image.",
    )
    created_at: datetime = Field(
        ...,
        description="Timestamp when the user was created (ISO 8601 format).",
        examples=["2025-01-01T00:00:00Z"],
    )
    updated_at: datetime = Field(
        ...,
        description="Timestamp when the user was last updated (ISO 8601 format).",
        examples=["2025-01-15T10:30:00Z"],
    )

    class Config:
        from_attributes = True


class UserListResponse(BaseModel):
    """Paginated list of users."""

    users: list[UserResponse] = Field(
        ...,
        description="Array of user objects.",
    )
    total: int = Field(
        ...,
        description="Total number of users matching the query (for pagination).",
        examples=[42],
    )
