"""Helpers shared by the tool modules: annotations, argument parsing, state lookups."""

from __future__ import annotations

import re
import time
from datetime import date, datetime, timezone
from typing import Any, NoReturn

from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations

from taxjar_mcp import client
from taxjar_mcp.tools._constants import (
    CODE_BY_NAME,
    DISTRICT_BY_CODE,
    FORM_TEXT_MAX,
    NAME_BY_CODE,
)

_ISO_RE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
_MDY_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


# --------------------------------------------------------------------------- annotations


def read_only(title: str) -> ToolAnnotations:
    """Annotations for a tool that only retrieves data (``readOnlyHint`` alone)."""
    return ToolAnnotations(title=title, readOnlyHint=True)


def write(title: str, *, destructive: bool) -> ToolAnnotations:
    """Annotations for a tool that writes to this app's own backend (closed world)."""
    return ToolAnnotations(
        title=title, readOnlyHint=False, destructiveHint=destructive, openWorldHint=False
    )


# --------------------------------------------------------------------------- errors


def fail(message: str) -> NoReturn:
    """Abort the tool call with a message the agent can act on."""
    raise ToolError(message)


# --------------------------------------------------------------------------- arguments


def parse_date(value: str, arg: str) -> date:
    """Parse ``YYYY-MM-DD`` or ``MM/DD/YYYY`` (what the UI date pickers produce)."""
    text = (value or "").strip()
    match = _ISO_RE.match(text)
    if match:
        year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
    else:
        match = _MDY_RE.match(text)
        if not match:
            fail(f"{arg}: '{value}' is not a date. Use YYYY-MM-DD or MM/DD/YYYY.")
        month, day, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
    try:
        return date(year, month, day)
    except ValueError:
        fail(f"{arg}: '{value}' is not a real calendar date. Use YYYY-MM-DD or MM/DD/YYYY.")


def clean_text(value: str, arg: str, *, max_length: int = FORM_TEXT_MAX) -> str:
    """Trim like the forms do and enforce the input's ``maxlength``."""
    text = (value or "").strip()
    if len(text) > max_length:
        fail(
            f"{arg}: {len(text)} characters is over the form's {max_length}-character limit."
        )
    return text


def resolve_state_code(value: str, arg: str = "state") -> str:
    """Accept a two-letter code (any case) or a full state name; return the code."""
    text = (value or "").strip()
    if not text:
        fail(f"{arg}: a US state is required (two-letter code such as 'CA', or its name).")
    upper = text.upper()
    if upper in DISTRICT_BY_CODE:
        return upper
    code = CODE_BY_NAME.get(text.lower())
    if code:
        return code
    fail(
        f"{arg}: '{value}' is not a US state. Use a two-letter code such as 'CA' or the full "
        "state name such as 'California'."
    )


def state_name(code: str) -> str:
    return NAME_BY_CODE.get(code.upper(), code)


_TODAY_TTL_SECONDS = 30.0
_today_cache: tuple[float, date] | None = None


def today() -> date:
    """The app's (possibly frozen) current date — what the UI treats as today.

    Asked from the backend itself (``GET /api/health`` reports its clock), so the server
    needs no date configuration of its own. The UTC calendar date of the timestamp is used.
    """
    global _today_cache
    now = time.monotonic()
    if _today_cache is not None and now - _today_cache[0] < _TODAY_TTL_SECONDS:
        return _today_cache[1]
    stamp = str((client.get("/api/health") or {}).get("timestamp") or "")
    try:
        parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        fail(
            "The backend's health check did not report a usable timestamp "
            f"({stamp!r}), so the app's current date is unknown."
        )
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc)
    value = parsed.date()
    _today_cache = (now, value)
    return value


def iso(value: date) -> str:
    return value.isoformat()


# --------------------------------------------------------------------------- backend lookups


def fetch_state_settings(code: str) -> dict[str, Any]:
    """``GET /api/account/state_settings/{code}`` with a 404 an agent can act on."""
    return client.get(
        f"/api/account/state_settings/{code}",
        not_found=(
            f"{state_name(code)} ({code}) is not one of this account's nexus states. "
            "Use list_nexus_states to see them, or add_nexus_state to add it."
        ),
    )


def require_active_nexus(settings: dict[str, Any], action: str) -> None:
    """The overview hides every Edit link once nexus has been removed in the state."""
    removed_on = settings.get("nexus_removed_on")
    if removed_on:
        code = settings.get("state_code", "")
        fail(
            f"Cannot {action}: nexus in {settings.get('state_name', code)} ({code}) was "
            f"removed on {removed_on}, and a removed state is read-only. "
            "Call reinstate_nexus first."
        )
