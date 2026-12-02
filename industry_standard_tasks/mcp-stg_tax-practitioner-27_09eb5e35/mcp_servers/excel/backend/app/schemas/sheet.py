"""Pydantic schemas for Sheet endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SheetBase(BaseModel):
    """Base schema for Sheet."""

    name: str = "Sheet1"
    sheet_index: int = 0
    frozen_rows: int = 0
    frozen_cols: int = 0
    default_row_height: int = 21
    default_col_width: int = 100
    is_hidden: bool = False
    is_protected: bool = False
    metadata_json: str | None = None


class SheetCreate(BaseModel):
    """Schema for creating a sheet."""

    workbook_id: str
    name: str = "Sheet1"
    sheet_index: int | None = None


class SheetUpdate(BaseModel):
    """Schema for updating a sheet."""

    name: str | None = None
    sheet_index: int | None = None
    frozen_rows: int | None = None
    frozen_cols: int | None = None
    default_row_height: int | None = None
    default_col_width: int | None = None
    is_hidden: bool | None = None
    is_protected: bool | None = None
    metadata_json: str | None = None


class SheetMove(BaseModel):
    """Schema for moving/reordering a sheet."""

    new_index: int


class SheetResponse(BaseModel):
    """Schema for sheet response."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    workbook_id: str
    name: str
    sheet_index: int
    frozen_rows: int
    frozen_cols: int
    default_row_height: int
    default_col_width: int
    is_hidden: bool
    is_protected: bool
    metadata_json: str | None = None
    is_deleted: bool = False
    created_at: datetime
    updated_at: datetime


class SheetListResponse(BaseModel):
    """Schema for list of sheets response."""

    sheets: list[SheetResponse]
    total: int


class RowMetadataUpdate(BaseModel):
    """Schema for updating row metadata."""

    height: int | None = None
    is_hidden: bool | None = None


class ColMetadataUpdate(BaseModel):
    """Schema for updating column metadata."""

    width: int | None = None
    is_hidden: bool | None = None


class RowMetadataResponse(BaseModel):
    """Schema for row metadata response."""

    model_config = ConfigDict(from_attributes=True)

    sheet_id: str
    row: int
    height: int | None = None
    is_hidden: bool = False


class ColMetadataResponse(BaseModel):
    """Schema for column metadata response."""

    model_config = ConfigDict(from_attributes=True)

    sheet_id: str
    col: int
    width: int | None = None
    is_hidden: bool = False
