"""Pydantic schemas for Block API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class BlockBase(BaseModel):
    """Base block schema."""

    document_id: int
    block_type: str | None = None
    block_index: int | None = None
    page_number: int | None = None
    content: str | None = None
    content_hash: str | None = None


class BlockCreate(BlockBase):
    """Schema for creating a new block."""

    pass


class BlockUpdate(BaseModel):
    """Schema for updating a block."""

    block_type: str | None = None
    block_index: int | None = None
    page_number: int | None = None
    content: str | None = None
    content_hash: str | None = None
    is_deleted: bool | None = None


class BlockResponse(BlockBase):
    """Schema for block response."""

    id: int
    created_at: datetime
    updated_at: datetime
    is_deleted: bool

    class Config:
        from_attributes = True


class BlockListResponse(BaseModel):
    """Schema for list of blocks."""

    blocks: list[BlockResponse]
    total: int
