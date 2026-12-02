"""/api/state endpoints for exporting/restoring full database state."""

from __future__ import annotations

import json
import time
from typing import Annotated, Any, Dict, List, Optional, Set

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.services import state_service

router = APIRouter(prefix="/state", tags=["state"], include_in_schema=False)


# Shared endpoint implementations
def _parse_exclusions(values: Optional[List[str]]) -> Dict[str, Set[str]]:
    """``["messages.body_html,attachments.file_data"]`` -> ``{table: {column}}``."""
    exclusions: Dict[str, Set[str]] = {}
    for value in values or []:
        for entry in value.split(","):
            entry = entry.strip()
            if not entry:
                continue
            table, _, column = entry.partition(".")
            if not table or not column:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid exclude entry {entry!r}; expected table.column",
                )
            exclusions.setdefault(table, set()).add(column)
    return exclusions


def _accepts_gzip(accept_encoding: str) -> bool:
    for coding in accept_encoding.split(","):
        name, _, params = coding.partition(";")
        if name.strip().lower() != "gzip":
            continue
        quality = params.strip().lower()
        if quality.startswith("q="):
            try:
                return float(quality[2:]) > 0
            except ValueError:
                return False
        return True
    return False


async def get_state_impl(
    request: Optional[Request] = None, exclude: Optional[List[str]] = None
) -> StreamingResponse:
    """Send the complete database snapshot as it is read, never buffered whole.

    A seeded database is routinely hundreds of MB of JSON. Built as one dict
    and serialised at the end, the client saw nothing until the last table was
    read and the process held the database in memory twice. Streamed, the
    first byte leaves immediately and memory stays flat.

    ``X-Accel-Buffering: no`` is not decoration: the combined image puts nginx
    in front of every app, and nginx buffers a proxied response by default —
    which would quietly turn this back into a buffered one.

    Without ``exclude`` the body is the same bytes it always was. With
    ``Accept-Encoding: gzip`` it is compressed only when ``attachments.file_data``
    is excluded. The gzip is sync-flushed per chunk, so it streams.
    """
    exclusions = _parse_exclusions(exclude)
    body = state_service.stream_state_bytes(exclude=exclusions)
    headers = {"X-Accel-Buffering": "no", "Cache-Control": "no-store", "Vary": "Accept-Encoding"}
    # Attachment bytes are already-compressed base64 (PDF/xlsx): deflate gains ~30% at a
    # fraction of plain throughput, so only compress when the client left them out.
    blobs_excluded = "file_data" in exclusions.get("attachments", set())
    if (request is not None and blobs_excluded
            and _accepts_gzip(request.headers.get("accept-encoding", ""))):
        body = state_service.gzip_stream(body, level=1)
        headers["Content-Encoding"] = "gzip"
    return StreamingResponse(body, media_type="application/json", headers=headers)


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
async def get_state(
    request: Request,
    exclude: Annotated[Optional[List[str]], Query()] = None,
) -> StreamingResponse:
    """Return the complete database snapshot grouped by table.

    ``?exclude=table.column[,table.column...]`` (also repeatable) sends those
    columns as ``null`` — every row and every key is still present, and the
    schema is unchanged. For example ``?exclude=attachments.file_data`` drops
    the base64 attachment bodies, most of this export by size. Entries naming a
    table or column that does not exist are ignored, so one list can be sent to
    every app; an entry without ``table.`` is a 400. Without it the body is
    byte-identical to the full export.

    With ``Accept-Encoding: gzip`` and ``attachments.file_data`` excluded, the
    body is gzip-compressed (level 1) as it streams; otherwise it is plain bytes
    (base64 attachments deflate slowly for little gain).
    """
    return await get_state_impl(request, exclude)


@router.post("")
async def restore_state(request: Request) -> Dict[str, Any]:
    """Restore the database to match the provided state payload."""
    return await restore_state_impl(request)
