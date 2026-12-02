"""Monkey-patch datetime/date helpers to return a configurable frozen date.

Import and call ``apply_datetime_override()`` once at app startup,
**before** any route modules are imported. When *current_date_iso* is
non-empty, every subsequent ``from datetime import datetime, date`` will
receive subclasses whose ``utcnow()``, ``now()``, and ``today()`` return
the frozen timestamp/date.
"""

from __future__ import annotations

import datetime as _dt_module


def apply_datetime_override(current_date_iso: str) -> None:
    """Replace ``datetime.datetime`` and ``datetime.date`` with frozen subclasses.

    Must be called **before** other application modules import ``datetime``.

    Args:
        current_date_iso: ISO 8601 string, e.g. ``"2026-02-15T00:00:00Z"``.
                          Empty string means "do nothing, use real time".
    """
    if not current_date_iso:
        return

    # Normalize timezone suffix so fromisoformat can parse it.
    clean = current_date_iso.replace("Z", "+00:00")
    parsed = _dt_module.datetime.fromisoformat(clean)
    # An aware timestamp has to be converted to UTC before tzinfo is dropped, or a
    # non-UTC offset silently becomes the wrong instant (2026-03-01T12:00+05:30
    # would freeze at 12:00 instead of 06:30). Naive input is left as-is.
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(_dt_module.timezone.utc)
    frozen = parsed.replace(tzinfo=None)
    frozen_date = frozen.date()

    class FrozenDate(_dt_module.date):
        """date subclass that returns a frozen value from today()."""

        @classmethod  # type: ignore[override]
        def today(cls) -> _dt_module.date:
            return cls(frozen_date.year, frozen_date.month, frozen_date.day)

    class FrozenDatetime(_dt_module.datetime):
        """datetime subclass that returns a frozen value from utcnow()/now()."""

        @classmethod
        def _from_frozen(cls, tz: _dt_module.tzinfo | None = None) -> _dt_module.datetime:
            return cls(
                frozen.year,
                frozen.month,
                frozen.day,
                frozen.hour,
                frozen.minute,
                frozen.second,
                frozen.microsecond,
                tzinfo=tz,
            )

        @classmethod  # type: ignore[override]
        def utcnow(cls) -> _dt_module.datetime:
            return cls._from_frozen()

        @classmethod  # type: ignore[override]
        def now(cls, tz: _dt_module.tzinfo | None = None) -> _dt_module.datetime:
            if tz is None:
                return cls._from_frozen()
            return cls._from_frozen(tz=_dt_module.timezone.utc).astimezone(tz)

    # Any subsequent ``from datetime import date, datetime`` gets these subclasses.
    _dt_module.date = FrozenDate  # type: ignore[misc]
    _dt_module.datetime = FrozenDatetime  # type: ignore[misc]
