"""Environment configuration for the Outlook MCP server.

The server's one input is the address of the app backend; everything it knows about the
mailbox it asks that backend over HTTP.

* ``RL_BACKEND_URL`` - base URL of the FastAPI backend (default ``http://127.0.0.1:8000``).
* ``MCP_TIMEZONE`` - optional IANA zone used where the web UI would use the browser's local
  time (the snooze presets "Tomorrow 08:00" etc., a snooze time given without an offset, the
  date quoted in replies and forwards). Default ``UTC``, which is also the app's display zone.
* ``MCP_TOOL_PROFILE`` - optional name of the tool profile to serve: ``full`` (default, every
  tool) or ``tasks`` (the subset listed in ``profiles/tasks.json``). See ``outlook_mcp.tool_profile``.

There is deliberately nothing else: the routes the tools call are the public ones the web UI
itself uses, so the server needs no key, and it never reads the backend's files.
"""

from __future__ import annotations

import os
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _env(*names: str) -> str:
    """First non-empty value among the given environment variable names."""
    for name in names:
        value = os.environ.get(name)
        if value is not None and value.strip() != "":
            return value.strip()
    return ""


BACKEND_VARIABLE = "RL_BACKEND_URL"


def backend_url() -> str:
    """Base URL of the backend, without a trailing slash.

    Configuration of this server only: no tool result and no error text prints it (or the
    variable's name) - callers are told about "the Outlook backend".
    """
    return (_env(BACKEND_VARIABLE) or "http://127.0.0.1:8000").rstrip("/")


TOOL_PROFILE_VARIABLE = "MCP_TOOL_PROFILE"


def tool_profile_name() -> str:
    """The requested tool profile as given ('' when unset or empty); checked in ``tool_profile``."""
    return _env(TOOL_PROFILE_VARIABLE)


def timezone_name() -> str:
    return _env("MCP_TIMEZONE") or "UTC"


def timezone() -> ZoneInfo:
    """Zone standing in for the browser's local time; falls back to UTC on a bad name."""
    try:
        return ZoneInfo(timezone_name())
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")
