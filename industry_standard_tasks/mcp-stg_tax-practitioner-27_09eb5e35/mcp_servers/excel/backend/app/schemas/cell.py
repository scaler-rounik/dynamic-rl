"""Pydantic schemas for Cell endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.sheet import ColMetadataResponse, RowMetadataResponse


class CellBase(BaseModel):
    """Base schema for Cell."""

    row: int
    col: int
    value: str | None = None
    formula: str | None = None
    data_type: str = "string"


class CellCreate(CellBase):
    """Schema for creating a cell."""

    sheet_id: str


class CellUpdate(BaseModel):
    """Schema for updating a cell."""

    value: str | None = None
    formula: str | None = None
    data_type: str | None = None
    format_hash: str | None = None
    note: str | None = None
    hyperlink: str | None = None
    dv: str | None = None


class CellResponse(CellBase):
    """Schema for cell response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    sheet_id: str
    display_value: str | None = None
    format_hash: str | None = None
    note: str | None = None
    hyperlink: str | None = None
    dv: str | None = None
    updated_at: datetime


class CellBatchOperation(BaseModel):
    """Schema for a single batch operation."""

    op: Literal["set", "delete", "clear"]
    row: int
    col: int
    value: str | None = None
    formula: str | None = None
    data_type: str | None = None
    format: dict | None = None
    hyperlink: str | None = None
    dv: str | None = None


class CellBatchRequest(BaseModel):
    """Schema for batch cell operations."""

    sheet_id: str
    operations: list[CellBatchOperation]


class CellBatchResponse(BaseModel):
    """Schema for batch operation response."""

    updated: int
    deleted: int
    errors: list[dict]


class ViewportRequest(BaseModel):
    """Schema for viewport request."""

    top: int = 0
    left: int = 0
    bottom: int = 100
    right: int = 26
    include_formats: bool = True


class ViewportResponse(BaseModel):
    """Schema for viewport response."""

    sheet_id: str
    cells: list[CellResponse]
    row_metadata: dict[int, RowMetadataResponse]
    col_metadata: dict[int, ColMetadataResponse]
    total_rows: int
    total_cols: int
    formats: dict[str, dict] | None = None


class CellRangeRequest(BaseModel):
    """Schema for range request."""

    start: str  # A1 notation
    end: str  # A1 notation


class CellPasteRequest(BaseModel):
    """Schema for paste operation."""

    source_range: dict  # {"sheet_id": str, "start": str, "end": str}
    target: str  # A1 notation
    paste_type: Literal["all", "values", "formats", "formulas"] = "all"


class CellFillRequest(BaseModel):
    """Schema for fill/autofill operation."""

    source_range: str  # "A1:A2"
    target_range: str  # "A1:A10"
    direction: Literal["down", "up", "left", "right"]


class CellFormatData(BaseModel):
    """Schema for cell format data."""

    font: dict | None = None
    fill: dict | None = None
    border: dict | None = None
    alignment: dict | None = None
    numberFormat: str | None = None
    protection: dict | None = None


class CellFormatResponse(BaseModel):
    """Schema for cell format response."""

    model_config = ConfigDict(from_attributes=True)

    format_hash: str
    format_data: str
    reference_count: int


class RowInsertRequest(BaseModel):
    """Schema for inserting rows."""

    at: int
    count: int = 1


class ColInsertRequest(BaseModel):
    """Schema for inserting columns."""

    at: int
    count: int = 1
