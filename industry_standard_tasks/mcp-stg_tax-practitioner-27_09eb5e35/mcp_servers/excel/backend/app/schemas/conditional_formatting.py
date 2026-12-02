"""Pydantic schemas for Conditional Formatting endpoints."""

import json
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DataBarStyle(BaseModel):
    """Data bar visual style matching frontend DataBarStyle interface."""

    model_config = ConfigDict(extra="allow")

    width: float = Field(..., description="0..1 ratio representing bar width")
    color: str = Field(..., description="Bar fill color (hex)")
    gradient: bool = Field(..., description="Whether to use gradient or solid fill")
    negative: bool = Field(..., description="Whether this represents a negative value")
    negativeColor: str | None = Field(None, description="Color for negative bars (hex)")
    axisPosition: float | None = Field(None, description="0..1 position of zero axis when range has negatives")


class IconSetStyle(BaseModel):
    """Icon set visual style matching frontend IconSetStyle interface."""

    model_config = ConfigDict(extra="allow")

    setId: str = Field(..., description="Icon set identifier")
    iconIndex: int = Field(..., description="Which icon (0 = best, N = worst)")
    showIconOnly: bool = Field(..., description="Hide cell value, show only icon")
    reversed: bool = Field(..., description="Whether icon order is reversed")


class ConditionalFormatStyle(BaseModel):
    """Format to apply when a rule matches. Uses same keys as frontend Cell interface."""

    model_config = ConfigDict(extra="allow")

    bg: str | None = Field(None, description="Background fill color (hex)")
    fc: str | None = Field(None, description="Font color (hex)")
    bl: bool | None = Field(None, description="Bold")
    it: bool | None = Field(None, description="Italic")
    ul: bool | None = Field(None, description="Underline")
    cl: bool | None = Field(None, description="Strikethrough")
    dataBar: DataBarStyle | None = Field(None, description="Data bar style for dataBar rules")
    iconSet: IconSetStyle | None = Field(None, description="Icon set style for iconSet rules")
    skipText: bool | None = Field(None, description="When true, canvas skips text rendering for this cell")


class ConditionalFormattingRuleCreate(BaseModel):
    """Schema for creating a conditional formatting rule."""

    rule_type: str = Field(..., description="Rule type, e.g. 'cellIs'")
    operator: str | None = Field(None, description="Operator, e.g. 'greaterThan', 'lessThan'")
    values: list[str] | None = Field(None, description="Comparison values")
    ranges: str = Field(..., description="Cell range in A1 notation, e.g. 'A1:B10'")
    format_style: ConditionalFormatStyle = Field(..., description="Format to apply when rule matches")
    priority: int | None = Field(None, description="Rule priority (lower = higher precedence)")
    stop_if_true: bool = Field(False, description="Stop evaluating lower-priority rules if this matches")


class ConditionalFormattingRuleUpdate(BaseModel):
    """Schema for updating a conditional formatting rule."""

    rule_type: str | None = Field(None, description="Rule type")
    operator: str | None = Field(None, description="Operator")
    values: list[str] | None = Field(None, description="Comparison values")
    ranges: str | None = Field(None, description="Cell range in A1 notation")
    format_style: ConditionalFormatStyle | None = Field(None, description="Format to apply")
    priority: int | None = Field(None, description="Rule priority")
    stop_if_true: bool | None = Field(None, description="Stop if true flag")
    enabled: bool | None = Field(None, description="Whether rule is enabled")


class ConditionalFormattingRuleResponse(BaseModel):
    """Schema for conditional formatting rule response."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Rule ID")
    sheet_id: str = Field(..., description="Sheet ID")
    rule_type: str = Field(..., description="Rule type")
    operator: str | None = Field(None, description="Operator")
    values: list[str] | None = Field(None, description="Comparison values")
    ranges: str = Field(..., description="Cell range in A1 notation")
    format_style: ConditionalFormatStyle = Field(..., description="Format to apply")
    priority: int = Field(..., description="Rule priority")
    stop_if_true: bool = Field(..., description="Stop if true flag")
    enabled: bool = Field(..., description="Whether rule is enabled")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")

    @field_validator("values", mode="before")
    @classmethod
    def deserialize_values(cls, v: Any) -> list[str] | None:
        """Deserialize JSON string to list."""
        if v is None:
            return None
        if isinstance(v, str):
            parsed: list[str] = list(json.loads(v))
            return parsed
        if isinstance(v, list):
            return [str(item) for item in v]
        return None

    @field_validator("format_style", mode="before")
    @classmethod
    def deserialize_format_style(cls, v: Any) -> dict[str, Any] | ConditionalFormatStyle:
        """Deserialize JSON string to dict."""
        if isinstance(v, str):
            parsed_dict: dict[str, Any] = dict(json.loads(v))
            return parsed_dict
        if isinstance(v, dict):
            result: dict[str, Any] = v
            return result
        if isinstance(v, ConditionalFormatStyle):
            return v
        return {}


class ConditionalFormattingRuleListResponse(BaseModel):
    """Schema for list of conditional formatting rules response."""

    rules: list[ConditionalFormattingRuleResponse] = Field(
        ..., description="List of conditional formatting rules"
    )
    total: int = Field(..., description="Total number of rules")


class ReorderRequest(BaseModel):
    """Schema for reordering conditional formatting rules."""

    rule_ids: list[int] = Field(
        ..., description="Ordered list of rule IDs (first = highest priority)"
    )


class BulkDeleteResponse(BaseModel):
    """Response for bulk delete operation."""

    deleted_count: int = Field(..., description="Number of rules deleted")
