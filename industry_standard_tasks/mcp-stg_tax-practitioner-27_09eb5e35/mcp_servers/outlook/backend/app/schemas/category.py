"""Pydantic schemas for Category API."""

from datetime import datetime

from pydantic import BaseModel, Field


class CategoryCreate(BaseModel):
    """Schema for creating a new category."""

    name: str = Field(..., min_length=1, max_length=255)
    color: str = Field(..., min_length=1, max_length=50)
    is_favorite: bool = Field(default=False)


class CategoryUpdate(BaseModel):
    """Schema for updating an existing category."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    color: str | None = Field(default=None, min_length=1, max_length=50)
    is_favorite: bool | None = Field(default=None)


class CategoryResponse(BaseModel):
    """Schema for category response."""

    id: int
    name: str
    color: str
    is_system: bool
    is_favorite: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
