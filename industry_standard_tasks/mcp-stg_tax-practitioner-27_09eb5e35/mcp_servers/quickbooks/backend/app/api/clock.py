"""The app's clock, for the frontend.

The frontend freezes the browser's ``Date`` to the same instant the backend runs
at (``frontend/lib/dateOverride.ts``). Reading it from here keeps a single source
of truth: ``RL_ENV_CURRENT_DATE``, else ``apps.<app>.reference_current_timestamp``
in config.yaml, resolved once by ``app.config.Settings``.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app import clock
from app.config import get_settings

router = APIRouter(prefix="/clock", tags=["clock"])


class ClockResponse(BaseModel):
    """The configured clock pin and the date the app treats as today."""

    reference_current_timestamp: str = Field(
        description='The pinned instant, or "" when the app runs on real time.',
        examples=["2026-09-25T17:00:00Z"],
    )
    today: str = Field(description="The app's current date (ISO).", examples=["2026-09-25"])


@router.get("", response_model=ClockResponse)
def get_clock() -> ClockResponse:
    """Return the pinned clock so every "today" in the UI matches the backend."""
    return ClockResponse(
        reference_current_timestamp=get_settings().current_date,
        today=clock.today().isoformat(),
    )
