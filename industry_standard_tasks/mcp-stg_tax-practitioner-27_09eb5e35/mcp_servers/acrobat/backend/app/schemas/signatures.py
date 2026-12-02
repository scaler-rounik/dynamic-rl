"""Pydantic schemas for the Fill-and-Sign signature library."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas._base import UtcModel


SignatureKind = Literal["signature", "initials"]
SignatureSource = Literal["type", "draw", "image"]


class SignatureSchema(UtcModel):
    id: str
    kind: SignatureKind
    source: SignatureSource
    text: str | None = None
    font_family: str | None = None
    image_data: str | None = None
    created_at: datetime


class SignatureCreate(BaseModel):
    kind: SignatureKind
    source: SignatureSource
    text: str | None = None
    font_family: str | None = None
    image_data: str | None = None


class SignatureListResponse(BaseModel):
    items: list[SignatureSchema]
