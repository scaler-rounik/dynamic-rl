"""Widget feedback schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

WidgetRating = Literal["up", "down"]

COMMENT_MAX_LENGTH = 2000


class WidgetFeedbackCreate(BaseModel):
    widget: str = Field(min_length=1, max_length=64)
    rating: WidgetRating
    comment: str | None = Field(default=None, max_length=COMMENT_MAX_LENGTH)


class WidgetFeedbackRecord(BaseModel):
    id: int
    widget: str
    rating: WidgetRating
    comment: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class WidgetFeedbackResponse(WidgetFeedbackRecord):
    """Create response. `is_first_submission` drives the success headline."""

    is_first_submission: bool


class WidgetFeedbackList(BaseModel):
    feedback: list[WidgetFeedbackRecord]
    total: int
