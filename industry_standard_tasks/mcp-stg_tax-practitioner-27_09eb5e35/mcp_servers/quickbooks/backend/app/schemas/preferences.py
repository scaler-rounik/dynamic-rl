"""Pydantic schemas for user preferences."""

from pydantic import BaseModel


class PreferencesResponse(BaseModel):
    """Response schema for user preferences."""

    pinned_ids: list[str]
    #: App ids in the user's chosen order; empty when they haven't reordered.
    section_order: list[str] = []

    model_config = {"from_attributes": True}


class PreferencesSave(BaseModel):
    """Request schema for saving user preferences."""

    pinned_ids: list[str]
    section_order: list[str] | None = None
