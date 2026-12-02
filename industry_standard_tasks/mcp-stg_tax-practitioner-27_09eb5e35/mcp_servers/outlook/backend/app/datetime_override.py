"""Monkey-patch datetime.utcnow() to return a configurable frozen date.

Import and call ``apply_datetime_override()`` once at app startup,
**before** any route modules are imported. When *current_date_iso* is
non-empty, every subsequent ``from datetime import datetime`` will
receive a subclass whose ``utcnow()`` returns the frozen timestamp.
"""

from __future__ import annotations

import datetime as _dt_module


def apply_datetime_override(current_date_iso: str) -> None:
    """Replace ``datetime.datetime`` with a subclass that freezes ``utcnow()``.

    Must be called **before** other application modules import ``datetime``.

    Args:
        current_date_iso: ISO 8601 string, e.g. ``"2025-09-15T00:00:00Z"``.
                          Empty string means "do nothing, use real time".
    """
    if not current_date_iso:
        return

    # Normalise timezone suffix so fromisoformat can parse it
    clean = current_date_iso.replace("Z", "+00:00")

    class FrozenDatetime(_dt_module.datetime):
        """datetime subclass that returns a frozen value from utcnow()."""

        @classmethod  # type: ignore[override]
        def utcnow(cls) -> _dt_module.datetime:
            return frozen

    # Build the instant from FrozenDatetime, not from the original class.
    # SQLAlchemy's SQLite dialect (and ``sqlite3``) are imported *after* this
    # patch, so the ``datetime.datetime`` they bind is FrozenDatetime. A plain
    # ``datetime`` therefore fails the dialect's ``isinstance`` check, falls
    # through to the DATE branch and is written with its time-of-day zeroed --
    # a frozen 09:00 lands in the database as 00:00:00.
    # ``fromisoformat``/``replace`` preserve the subclass.
    frozen = FrozenDatetime.fromisoformat(clean).replace(tzinfo=None)

    # Replace the datetime class on the module.
    # Any subsequent ``from datetime import datetime`` gets FrozenDatetime.
    _dt_module.datetime = FrozenDatetime  # type: ignore[misc]
