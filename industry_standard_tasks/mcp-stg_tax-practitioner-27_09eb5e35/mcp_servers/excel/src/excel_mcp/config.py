"""Environment-only configuration for the Excel MCP server.

The server's one input is ``RL_BACKEND_URL``. It holds no credential: every route the tools
call is one of the app's public feature routes, the same ones the web UI calls from the
browser. It reads no app configuration file, opens no database and imports no backend code.
``MCP_TOOL_PROFILE`` only selects which of the tools are served (see ``profile.py``).
"""

from __future__ import annotations

import os
import re
from urllib.parse import unquote

# The harness's and the hub's routes (relative to ``/api``). No tool may call them (see ``client.py``).
PROTECTED_API_PATHS: tuple[str, ...] = (
    "/state", "/v2/state", "/schema", "/grade", "/sql", "/dbchangelog", "/seed",
    "/docs", "/redoc", "/openapi.json", "/webhook", "/reset",
)

# What no decoded segment of a feature route holds: a character that would end the segment, the
# path or the request target, a leftover '%', or a control character.
_BAD_SEGMENT = re.compile(r"[/\\?#%\x00-\x1f\x7f]")


def _decoded(segment: str) -> str | None:
    """``segment`` percent-decoded until it no longer changes (None if it never settles)."""
    for _ in range(8):
        plain: str = unquote(segment)
        if plain == segment:
            return plain
        segment = plain
    return None


def route_problem(path: str) -> str | None:
    """Why no request may be sent to ``path``, or None when it is a plain feature route.

    ``path`` is what follows ``/api`` ("/sheets/<id>/move"), raw as sent (escapes included), with
    no query. Each segment is decoded until stable, as nginx in front of the app decodes it before
    routing ('%2e%2e', '%2f' included). A decoded segment that is empty, '.' or '..', or holds '/',
    '\\', '?', '#', '%' or a control character would make the request land on another route than
    the one written, so it is refused; so is every harness or hub route (any case).
    """
    if not path.startswith("/"):
        return "it is not one of the app's /api routes"
    raw_segments: list[str] = path[1:].split("/")
    if len(raw_segments) > 1 and raw_segments[-1] == "":
        raw_segments.pop()  # a trailing slash
    segments: list[str] = []
    for raw in raw_segments:
        segment: str | None = _decoded(raw)
        if segment is None or _BAD_SEGMENT.search(segment):
            return "a path segment holds an escaped or reserved character ('/', '\\', '?', '#', '%' or a control character)"
        if not segment:
            return "it has an empty path segment"
        if not segment.strip("."):
            return "it has a '.' or '..' path segment"
        segments.append(segment)
    route: str = "/" + "/".join(segments).lower()
    if any(route == p or route.startswith(f"{p}/") for p in PROTECTED_API_PATHS):
        return "it is one of the app's harness or hub routes, which this server never calls"
    return None

# The user an earlier build of the web UI acts as (``FALLBACK_USER_ID`` in
# ``contexts/AppContext.tsx`` of the build in the 2026-10-04 suite image). The pinned build asks
# ``GET /api/users/me`` instead; ``identity.current_user`` asks the way the backend's own UI does.
UI_USER_ID: int = 1


def _env(name: str) -> str:
    value: str | None = os.environ.get(name)
    return value.strip() if value is not None else ""


def backend_url() -> str:
    """Base URL of the app's own FastAPI backend (no trailing slash, no ``/api``)."""
    return (_env("RL_BACKEND_URL") or "http://127.0.0.1:8000").rstrip("/")


def tool_profile() -> str:
    """Raw ``MCP_TOOL_PROFILE`` (trimmed; empty when unset). Validated in ``profile.py``."""
    return _env("MCP_TOOL_PROFILE")


def request_timeout() -> float:
    """Seconds per backend request (optional ``EXCEL_MCP_HTTP_TIMEOUT``, default 60)."""
    raw: str = _env("EXCEL_MCP_HTTP_TIMEOUT")
    try:
        return float(raw) if raw else 60.0
    except ValueError:
        return 60.0
