"""Pydantic schemas for category endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CategoryCreate(BaseModel):
    """Request body for creating a category."""

    name: str
    parent_id: int | None = None


class CategoryUpdate(BaseModel):
    """Request body for updating a category."""

    name: str | None = None
    parent_id: int | None = None


class CategoryResponse(BaseModel):
    """Response schema for a category row."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    name: str
    parent_id: int | None = None
    parent_name: str | None = None
    depth: int = 0
    has_children: bool = False
    item_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None


class CategoryList(BaseModel):
    """Response schema for listing categories."""

    categories: list[CategoryResponse]
    total: int
