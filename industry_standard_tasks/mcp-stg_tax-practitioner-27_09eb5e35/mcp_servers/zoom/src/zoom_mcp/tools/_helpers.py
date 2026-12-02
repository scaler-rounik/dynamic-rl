"""Shared helpers for Zoom MCP tools: response envelope, errors, formatting.

Mirrors the Snowflake reference's ``_helpers`` module so every tool returns a
consistent JSON string. Zoom does not publish its internal success envelope, so
``enrich_response`` is an intentional no-op passthrough — responses match the
tools' published ``outputSchema`` exactly. Centralizing it here means we can add
an envelope later in one place.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


def enrich_response(result: dict[str, Any]) -> dict[str, Any]:
    """Post-process a tool result before serialization.

    No-op passthrough today (Zoom's success responses are the bare schema). Kept
    as the single choke-point for any future envelope/metadata injection.
    """
    return result


def zoom_error(message: str, code: int | str = "bad_request") -> dict[str, Any]:
    """Standard error body for tool-internal failures (not protocol errors)."""
    return {"error": {"code": code, "message": message}}


def to_iso(value: datetime | None) -> str:
    """Format a datetime as Zoom-style ISO 8601 with a trailing ``Z`` (UTC)."""
    if value is None:
        return ""
    if value.tzinfo is None:
        return value.strftime("%Y-%m-%dT%H:%M:%SZ")
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def end_time(start: datetime | None, duration_minutes: int | None) -> str:
    """Compute an ISO end-time from a start + duration in minutes."""
    if start is None:
        return ""
    return to_iso(start + timedelta(minutes=duration_minutes or 0))


def as_int(value: Any, default: int = 0) -> int:
    """Best-effort int coercion (Zoom meeting numbers are numeric strings)."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def clamp_page_size(value: Any, default: int, lo: int = 1, hi: int = 300) -> int:
    """Coerce + clamp a page_size argument."""
    size = as_int(value, default)
    return max(lo, min(hi, size))
