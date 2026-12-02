"""Pydantic schemas for Folder API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class FolderBase(BaseModel):
    """Base folder schema."""

    name: str
    parent_folder_id: int | None = None


class FolderCreate(FolderBase):
    """Schema for creating a new folder."""

    owner_id: int


class FolderUpdate(BaseModel):
    """Schema for updating a folder."""

    name: str | None = None
    parent_folder_id: int | None = None


class FolderResponse(FolderBase):
    """Schema for folder response."""

    id: int
    owner_id: int
    created_at: datetime
    updated_at: datetime
    is_deleted: bool
    deleted_at: datetime | None = None

    class Config:
        from_attributes = True


class FolderListResponse(BaseModel):
    """Schema for list of folders."""

    folders: list[FolderResponse]
    total: int


class FolderWithContentsResponse(FolderResponse):
    """Schema for folder with its contents (subfolders and documents)."""

    subfolders: list[FolderResponse] = []
    document_count: int = 0
