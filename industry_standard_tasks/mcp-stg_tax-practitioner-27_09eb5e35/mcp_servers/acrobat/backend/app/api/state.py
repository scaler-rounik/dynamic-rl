"""/api/state endpoints for exporting/restoring full database state."""

from __future__ import annotations

import json
import time
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.services import state_service

router = APIRouter(prefix="/state", tags=["state"], include_in_schema=False)


# Shared endpoint implementations
async def get_state_impl() -> StreamingResponse:
    """Send the complete database snapshot as it is read, never buffered whole.

    Built as one dict and serialised at the end, the client saw nothing until
    the last table was read and the process held the database in memory twice.
    Streamed, the first byte leaves immediately and memory stays flat. The body
    is byte-for-byte the document the buffered endpoint returned.

    ``X-Accel-Buffering: no`` is not decoration: the combined image puts nginx
    in front of every app, and nginx buffers a proxied response by default,
    which would quietly turn this back into a buffered one.

    In-process callers (the grader) keep using ``state_service.export_state()``.
    """
    return StreamingResponse(
        state_service.stream_state_bytes(),
        media_type="application/json",
        headers={"X-Accel-Buffering": "no"},
    )


async def restore_state_impl(request: Request) -> Dict[str, Any]:
    """Restore the database to match the provided state payload."""
    t0 = time.monotonic()
    try:
        body = await request.body()
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {exc}") from exc
    except Exception as exc:  # pragma: no cover
        raise HTTPException(status_code=400, detail=f"Failed to read request body: {exc}") from exc

    state = payload.get("state")
    if not isinstance(state, dict):
        raise HTTPException(
            status_code=400, detail="Request must contain a 'state' dictionary payload."
        )

    result = await state_service.restore_state(state)
    elapsed = time.monotonic() - t0
    result["elapsed_seconds"] = round(elapsed, 3)
    return result


# API endpoints
@router.get("")
async def get_state() -> StreamingResponse:
    """Return the complete database snapshot grouped by table."""
    return await get_state_impl()


@router.post("")
async def restore_state(request: Request) -> Dict[str, Any]:
    """Restore the database to match the provided state payload."""
    return await restore_state_impl(request)
