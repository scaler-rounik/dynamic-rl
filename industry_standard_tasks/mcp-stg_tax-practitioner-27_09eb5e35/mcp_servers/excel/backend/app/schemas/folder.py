"""Pydantic schemas for Folder endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class FolderBase(BaseModel):
    """Base schema for Folder."""

    name: str
    parent_folder_id: int | None = None


class FolderCreate(FolderBase):
    """Schema for creating a folder."""

    owner_id: int


class FolderUpdate(BaseModel):
    """Schema for updating a folder."""

    name: str | None = None
    parent_folder_id: int | None = None


class FolderMove(BaseModel):
    """Schema for moving a folder."""

    parent_folder_id: int | None = None


class FolderResponse(FolderBase):
    """Schema for folder response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int
    is_deleted: bool = False
    created_at: datetime
    updated_at: datetime


class FolderWithContentsResponse(FolderResponse):
    """Schema for folder with contents."""

    subfolders: list["FolderResponse"] = []
    workbook_count: int = 0


class FolderListResponse(BaseModel):
    """Schema for list of folders response."""

    folders: list[FolderResponse]
    total: int
