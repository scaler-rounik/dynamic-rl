"""Configuration for the QuickBooks MCP server: two environment variables.

* ``RL_BACKEND_URL``    base URL of the QuickBooks app (default ``http://127.0.0.1:8000``); the
                        server calls ``<base>/api/...``
* ``MCP_TOOL_PROFILE``  which tools are served: unset, empty or ``full`` = every tool;
                        ``tasks`` = the subset listed in ``profiles/tasks.json`` (see ``tool_profile.py``)

That is all the server reads. It holds no credential, opens no database file and reads no
application config file: every tool goes through the backend's public feature routes, the same
ones the web UI calls. The signed-in user (``GET /api/session``) and the app's own current date
(``GET /api/clock``) are asked from the backend. The harness's and the hub's routes
(``PROTECTED_PATHS``) are never called, nor any path that could turn into one once decoded
(``route_problem``).
"""

from __future__ import annotations

import os
from urllib.parse import unquote

DEFAULT_BACKEND_URL = "http://127.0.0.1:8000"

# Paths (under /api) the harness and the hub own. The server never calls them; client.py refuses
# them before a request is made.
PROTECTED_PATHS = (
    "/state", "/v2/state", "/schema", "/grade", "/sql", "/dbchangelog", "/seed",
    "/docs", "/redoc", "/openapi.json", "/webhook", "/reset",
)


def is_protected(route: str) -> bool:
    """True when ``route`` (the part after ``/api``, no query) is a harness or hub route, in any case."""
    low = route.lower()
    return any(low == p or low.startswith(p + "/") or low.startswith(p + ".") for p in PROTECTED_PATHS)


def route_problem(path: str, base_path: str = "") -> str | None:
    """Why no request may go to ``path``, or None when it is a plain feature route.

    ``path`` is the path exactly as it is sent (``httpx.URL.raw_path``, a query is ignored) and
    ``base_path`` the path part of ``RL_BACKEND_URL``. The proxy in front of the backend
    percent-decodes a path (``%2f`` included) and resolves '.' and '..' before routing, so each
    segment is decoded until it no longer changes and refused when it is empty (a trailing
    slash excepted), only dots, or holds '/', '\\', '?', '#' or a control character; the decoded
    path must stay under ``/api/`` and not be a harness or hub route. The message never repeats
    the path.
    """
    path = path.split("?", 1)[0]
    if not path.startswith(base_path + "/"):
        return "it is outside the app's routes"
    segments = path[len(base_path) + 1:].split("/")
    decoded: list[str] = []
    for index, segment in enumerate(segments):
        for _ in range(8):
            once = unquote(segment)
            if once == segment:
                break
            segment = once
        if segment == "":
            if index == len(segments) - 1 and index > 0:
                continue  # a trailing slash
            return "it has an empty path segment"
        if not segment.strip().strip("."):
            return "it has a '.' or '..' path segment"
        if any(ch in "/\\?#" or ord(ch) < 32 or ord(ch) == 127 for ch in segment):
            return "a path segment holds '/', '\\', '?', '#' or a control character"
        decoded.append(segment)
    if not decoded or decoded[0].lower() != "api" or len(decoded) < 2:
        return "it is not one of the app's /api routes"
    if is_protected("/" + "/".join(decoded[1:])):
        return "it is one of the app's harness or hub routes, which this server never uses"
    return None


def backend_url() -> str:
    return (os.environ.get("RL_BACKEND_URL") or DEFAULT_BACKEND_URL).rstrip("/")


def tool_profile() -> str:
    """The requested tool profile, exactly as given; unset or blank means ``full``."""
    return (os.environ.get("MCP_TOOL_PROFILE") or "").strip() or "full"
