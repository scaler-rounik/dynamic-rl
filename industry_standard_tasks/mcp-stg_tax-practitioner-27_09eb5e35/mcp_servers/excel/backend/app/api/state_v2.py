"""/api/v2/state endpoint - uses same implementation as /api/state."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Request

from app.api.state import get_state_impl, restore_state_impl
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/v2/state", tags=["state-v2"], include_in_schema=False)


@router.get("", include_in_schema=False)
@router.get("/")
async def get_state() -> StreamingResponse:
    """Return the complete database snapshot grouped by table."""
    return await get_state_impl()


@router.post("", include_in_schema=False)
@router.post("/")
async def restore_state(request: Request) -> Dict[str, Any]:
    """Restore the database to match the provided state payload."""
    return await restore_state_impl(request)
