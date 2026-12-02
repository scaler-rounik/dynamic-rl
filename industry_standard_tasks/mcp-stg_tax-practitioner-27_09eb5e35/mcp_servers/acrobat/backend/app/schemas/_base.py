"""Common base for all API response schemas.

The whole backend stores ``datetime`` values as **naive UTC**: every write
goes through ``datetime.now(timezone.utc).replace(tzinfo=None)`` and the
SQLAlchemy columns are declared ``DateTime(timezone=False)``. Numerically
the value is UTC, but it carries no tzinfo, so when Pydantic serializes
the field it emits a bare ISO string like ``"2026-05-06T16:30:00"`` —
no ``Z``, no offset.

The browser then receives that bare string and ``new Date(...)`` interprets
it as **local time**, which silently shifts every timestamp by the user's
UTC offset. Single-machine dev hides the bug because the writer and
reader are in the same timezone, but as soon as the server's clock or a
second viewer differs from the author, displayed times go wrong.

This base fixes that uniformly: every ``datetime`` field on a subclass is
serialized as an ISO string with a trailing ``Z``, so the JS Date
constructor parses it as UTC and converts to whatever the viewer's local
timezone is. Naive values are assumed UTC (matching how we write them);
aware values are converted to UTC first so callers can't accidentally
emit a non-UTC offset.

Subclass instead of ``BaseModel`` whenever a schema carries a datetime
field.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, field_serializer


class UtcModel(BaseModel):
    """Pydantic base whose ``datetime`` fields always emit ``...Z`` (UTC)."""

    @field_serializer("*", when_used="json", check_fields=False)
    def _serialize_datetime_as_utc(self, value: Any) -> Any:
        if not isinstance(value, datetime):
            return value
        if value.tzinfo is None:
            # Naive — we treat all stored datetimes as UTC by convention.
            value = value.replace(tzinfo=timezone.utc)
        else:
            value = value.astimezone(timezone.utc)
        # Drop the "+00:00" tail that ``isoformat`` adds for aware UTC times
        # and replace it with the canonical ``Z`` suffix the JS Date
        # constructor recognises as UTC.
        return value.isoformat().replace("+00:00", "Z")
