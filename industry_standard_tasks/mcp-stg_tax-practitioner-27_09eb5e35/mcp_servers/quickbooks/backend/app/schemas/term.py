"""Pydantic schemas for Term endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class TermCreate(BaseModel):
    """Request body for creating a term.

    The `terms` table itself only stores a name, but the Bill form collects a full
    due configuration. Those values are carried into the mirrored `payment_terms`
    row, which does have the columns — otherwise the user's input is silently lost.
    """

    name: str
    due_type: str = "fixed"
    due_days: int | None = None
    day_of_month: int | None = None
    days_of_due_date: int | None = None


class TermResponse(BaseModel):
    """Response schema for a single term."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    is_active: bool
    created_at: datetime | None = None


class TermList(BaseModel):
    """Response schema for listing terms."""

    terms: list[TermResponse]
    total: int
