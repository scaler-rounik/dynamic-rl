"""Environment-only configuration for the Acrobat MCP server.

The server has exactly one input:

* ``RL_BACKEND_URL``  - base URL of the app's FastAPI backend
  (default ``http://127.0.0.1:8000``). Every tool goes through its ``/api`` routes.

and two optional settings:

* ``RL_BACKEND_TIMEOUT`` - per-request timeout in seconds (default 60);
* ``MCP_TOOL_PROFILE``   - which tools the server offers: unset, empty or ``full`` for all
  of them, ``tasks`` for the list in ``profiles/tasks.json`` (see ``acrobat_mcp.profile``).
  It selects among the server's own tools; it is not a second way into the app.

The server holds no credential. The app's feature routes are public; the harness's
routes and the hub's (see ``PROTECTED_PATHS``) are never called, whether or not the
backend asks for a key on them: ``acrobat_mcp.client`` refuses to send a request to any,
and to any path that is not a plain feature route (``route_problem``), so that no id put
into a path can turn it into one of them.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache

DEFAULT_BACKEND_URL = "http://127.0.0.1:8000"

# Harness / introspection routes of the app, and the hub's delivery route. They expose or
# replace the whole state, or take events from the suite's hub; a tool must never touch them.
# The backend guards only some of them (at this app version /api/state, /api/v2/state and
# /api/schema answer without a key by design), so the refusal here does not depend on its auth.
PROTECTED_PATHS: tuple[str, ...] = (
    "/api/state",
    "/api/v2/state",
    "/api/schema",
    "/api/grade",
    "/api/sql",
    "/api/dbchangelog",
    "/api/seed",
    "/api/docs",
    "/api/redoc",
    "/api/openapi.json",
    "/api/webhook",
)


# One segment of a feature route's path. The constant parts ("files", "delete-pages", "v1") and
# every id put into a path (tools check those with ``tools._common.path_id``) are made of these.
_SEGMENT = re.compile(r"[A-Za-z0-9._~-]+")


def is_protected_path(path: str) -> bool:
    """True when ``path`` is one of the app's harness routes.

    Same prefix test as the backend's auth middleware (``path.startswith(...)``).
    """
    clean = "/" + path.split("?", 1)[0].lstrip("/")
    return any(clean.startswith(p) for p in PROTECTED_PATHS)


def route_problem(path: str) -> str | None:
    """Why no request may be sent to ``path``, or None when it is a plain feature route.

    ``path`` is what follows the backend's base URL, without a query ("/api/files/<id>/content").
    A '.' or '..' segment, an empty segment, or a character that the HTTP library, a proxy or the
    backend could turn into one ('%', '\\', '?', '#', a space, a control character) would make the
    request land on another route than the one written - for instance a harness route - so any
    of them is refused, and so is every harness or hub route itself.
    """
    if not path.startswith("/api/"):
        return "it is not one of the app's /api routes"
    segments = path[1:].split("/")
    if segments[-1] == "":
        segments.pop()  # a trailing slash
    for segment in segments:
        if not segment:
            return "it has an empty path segment"
        if not segment.strip("."):
            return "it has a '.' or '..' path segment"
        if not _SEGMENT.fullmatch(segment):
            return "a path segment holds a character that no route or id has"
    if is_protected_path(path):
        return "it is one of the app's harness or hub routes, which this server never uses"
    return None


def get_tool_profile() -> str:
    """The raw ``MCP_TOOL_PROFILE`` value, trimmed ('' when unset). ``acrobat_mcp.profile`` judges it."""
    return os.environ.get("MCP_TOOL_PROFILE", "").strip()


@dataclass(frozen=True)
class Settings:
    backend_url: str
    timeout: float


@lru_cache
def get_settings() -> Settings:
    backend_url = (os.environ.get("RL_BACKEND_URL", "").strip() or DEFAULT_BACKEND_URL).rstrip("/")
    try:
        timeout = float(os.environ.get("RL_BACKEND_TIMEOUT", "").strip() or 60)
    except ValueError:
        timeout = 60.0
    return Settings(backend_url=backend_url, timeout=timeout)
