"""Pydantic schemas for UserSettings API."""

from pydantic import BaseModel, Field


class UserSettingsResponse(BaseModel):
    """Schema for user settings response."""

    language: str
    date_format: str
    time_format: str
    search_scope: int
    include_deleted_items: bool
    show_top_results: bool

    class Config:
        from_attributes = True


class UserSettingsUpdate(BaseModel):
    """Schema for updating user settings (all fields optional for partial update)."""

    language: str | None = Field(default=None, max_length=20)
    date_format: str | None = Field(default=None, max_length=20)
    time_format: str | None = Field(default=None, max_length=20)
    search_scope: int | None = Field(default=None, ge=0, le=2)
    include_deleted_items: bool | None = Field(default=None)
    show_top_results: bool | None = Field(default=None)
