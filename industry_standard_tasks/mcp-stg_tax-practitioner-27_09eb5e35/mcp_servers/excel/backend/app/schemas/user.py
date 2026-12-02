"""Pydantic schemas for User endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr


class UserBase(BaseModel):
    """Base schema for User."""

    email: EmailStr
    name: str | None = None
    avatar_url: str | None = None


class UserCreate(UserBase):
    """Schema for creating a user."""

    password: str | None = None


class UserUpdate(BaseModel):
    """Schema for updating a user."""

    email: EmailStr | None = None
    name: str | None = None
    avatar_url: str | None = None
    password: str | None = None


class UserResponse(UserBase):
    """Schema for user response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    is_deleted: bool = False
    created_at: datetime
    updated_at: datetime


class UserListResponse(BaseModel):
    """Schema for list of users response."""

    users: list[UserResponse]
    total: int


class UserSearchResponse(BaseModel):
    """Schema for user search response."""

    users: list[UserResponse]
    total: int
