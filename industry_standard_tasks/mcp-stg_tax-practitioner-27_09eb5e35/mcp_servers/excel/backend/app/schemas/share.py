"""Pydantic schemas for Share and Link endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# Workbook Share schemas
class WorkbookShareBase(BaseModel):
    """Base schema for WorkbookShare."""

    permission: Literal["view", "comment", "edit"] | None = "view"


class WorkbookShareCreate(WorkbookShareBase):
    """Schema for creating a share."""

    workbook_id: str
    shared_with_user_id: int
    shared_by: int | None = None


class WorkbookShareUpdate(BaseModel):
    """Schema for updating a share."""

    permission: Literal["view", "comment", "edit"] | None = None


class WorkbookShareResponse(WorkbookShareBase):
    """Schema for share response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    workbook_id: str
    shared_with_user_id: int
    shared_by: int | None
    shared_at: datetime


class WorkbookShareListResponse(BaseModel):
    """Schema for list of shares response."""

    shares: list[WorkbookShareResponse]
    total: int


# Workbook Link schemas
class WorkbookLinkBase(BaseModel):
    """Base schema for WorkbookLink."""

    permission: Literal["view", "comment", "edit"] | None = "view"
    expires_at: datetime | None = None


class WorkbookLinkCreate(WorkbookLinkBase):
    """Schema for creating a link."""

    workbook_id: str
    created_by: int
    password: str | None = Field(None, description="Optional password to protect the link")


class WorkbookLinkUpdate(BaseModel):
    """Schema for updating a link."""

    permission: Literal["view", "comment", "edit"] | None = Field(
        None, description="Permission level"
    )
    expires_at: datetime | None = Field(None, description="Expiration datetime")
    password: str | None = Field(None, description="Password to protect the link")
    remove_password: bool = Field(False, description="Remove existing password")
    remove_expiration: bool = Field(False, description="Remove expiration date")


class WorkbookLinkValidatePasswordRequest(BaseModel):
    """Schema for validating a link password."""

    password: str = Field(..., description="Password to validate")


class WorkbookLinkResponse(WorkbookLinkBase):
    """Schema for link response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    workbook_id: str
    link_token: str
    is_active: bool
    created_by: int
    created_at: datetime
    access_count: int
    has_password: bool = Field(False, description="Whether the link has a password set")


class WorkbookLinkValidateResponse(BaseModel):
    """Schema for link validation response."""

    valid: bool
    workbook_id: str | None = None
    permission: str | None = None
    expired: bool = False
    requires_password: bool = Field(False, description="Whether the link requires a password")


class WorkbookLinkListResponse(BaseModel):
    """Schema for list of links response."""

    links: list[WorkbookLinkResponse]
    total: int
