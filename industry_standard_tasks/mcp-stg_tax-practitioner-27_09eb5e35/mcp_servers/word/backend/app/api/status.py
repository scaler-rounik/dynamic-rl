"""Status endpoint - returns same as /api/health."""

from __future__ import annotations

from fastapi import APIRouter, Response

from app.api.health import _health_check

router = APIRouter(prefix="/status", tags=["status"])


@router.get("", summary="Return service status.")
async def status(response: Response) -> dict[str, str | None]:
    """Status endpoint with database connectivity check (same as /api/health)."""
    return _health_check(response)
