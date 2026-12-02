"""Pydantic schemas for the pdf_annotations endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


AnnotationKind = Literal[
    "highlight",
    "underline",
    "strikethrough",
    "rectangle",
    "circle",
    "line",
    "arrow",
    "draw",
    "text-box",
    "fill-check",
    "fill-cross",
    "fill-dot",
    "fill-ring",
    "fill-strike",
]


class AnnotationRect(BaseModel):
    """A normalized 0..1 page-relative rectangle. CSS coords (y grows down)."""

    x: float
    y: float
    w: float
    h: float


class AnnotationPoint(BaseModel):
    """A normalized 0..1 page-relative point."""

    x: float
    y: float


class AnnotationItem(BaseModel):
    """A single annotation on one PDF page (text or shape).

    Frontend keeps adding optional fields (text-box content, font size, etc.)
    without coordinated schema bumps. ``extra="allow"`` round-trips unknown
    keys through ``model_dump`` rather than silently dropping them — that's
    the difference between "shape comes back with a stroke" and "shape comes
    back as a 0-pixel invisible line".
    """

    model_config = ConfigDict(extra="allow")

    id: str = Field(..., description="Stable client-generated id (uuid).")
    kind: AnnotationKind
    page: int = Field(..., ge=1, description="1-based page number.")
    color: str = Field(..., description="CSS hex color, e.g. '#ffd84a'.")
    opacity: float | None = Field(
        default=None,
        description="0..1 opacity applied at render time. Defaults vary by kind.",
    )
    rects: list[AnnotationRect] = Field(default_factory=list)
    points: list[AnnotationPoint] | None = Field(
        default=None,
        description="Free-draw path points. Only set when kind == 'draw'.",
    )
    stroke_width: float | None = Field(
        default=None,
        description="Stroke width for shape/draw kinds, in CSS pixels.",
    )
    text: str | None = Field(
        default=None,
        description="Text content for text-box annotations.",
    )
    font_size: float | None = Field(
        default=None,
        description="Font size in CSS pixels for text-box annotations.",
    )
    created_at: str | None = Field(
        default=None,
        description="ISO timestamp at creation time. Optional; backend ignores it.",
    )


class AnnotationsResponse(BaseModel):
    file_id: str
    version: int
    annotations: list[AnnotationItem]


class AnnotationsUpsertRequest(BaseModel):
    annotations: list[AnnotationItem]
