"""Pydantic schemas for the fill_sign_placements endpoints.

The frontend Stamp union (signature/initials/glyph/text/image) is encoded as a
free-form JSON object; we accept any shape and round-trip it. The backend does
not interpret stamp internals — it only stores/returns the array atomically.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class PlacementItem(BaseModel):
    """A single fill-sign placement on a PDF page."""

    model_config = ConfigDict(extra="allow")

    id: str = Field(..., description="Stable client-generated id.")
    pageIndex: int = Field(..., ge=1, description="1-based page number.")
    x: float = Field(..., description="0..1 of page width — top-left x.")
    y: float = Field(..., description="0..1 of page height — top-left y.")
    w: float = Field(..., description="0..1 of page width.")
    h: float = Field(..., description="0..1 of page height.")
    rotation: float | None = Field(default=None, description="Degrees clockwise.")
    stamp: dict[str, Any] = Field(
        ...,
        description="Frontend Stamp object (kind discriminated). Round-tripped as-is.",
    )


class PlacementsResponse(BaseModel):
    file_id: str
    version: int
    placements: list[PlacementItem]


class PlacementsUpsertRequest(BaseModel):
    placements: list[PlacementItem]
