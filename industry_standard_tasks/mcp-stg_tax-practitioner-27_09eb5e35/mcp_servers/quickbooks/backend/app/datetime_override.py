"""Monkey-patch the stdlib clock to a configurable frozen date.

Import and call ``apply_datetime_override()`` once at app startup,
**before** any route modules are imported. When *current_date_iso* is
non-empty, every subsequent ``from datetime import datetime`` / ``date``
receives a subclass whose "now" accessors return the frozen value.

Patching the stdlib rather than threading a clock helper through call sites
means every existing ``datetime.now()`` / ``date.today()`` honours the
override automatically — a missed call site can't silently read the real
clock. Use :func:`app.clock.today` in new code to make the intent explicit.
"""

from __future__ import annotations

import datetime as _dt_module


def apply_datetime_override(current_date_iso: str) -> None:
    """Freeze ``datetime.now/utcnow/today`` and ``date.today`` to a fixed date.

    Must be called **before** other application modules import ``datetime``.

    Args:
        current_date_iso: ISO 8601 string, e.g. ``"2026-03-12"`` or
                          ``"2026-03-12T00:00:00Z"``.
                          Empty string means "do nothing, use real time".
    """
    if not current_date_iso:
        return

    # Normalise timezone suffix so fromisoformat can parse it
    clean = current_date_iso.replace("Z", "+00:00")
    frozen = _dt_module.datetime.fromisoformat(clean).replace(tzinfo=None)
    frozen_date = frozen.date()

    class FrozenDatetime(_dt_module.datetime):
        """datetime subclass whose "now" accessors return a frozen value."""

        @classmethod  # type: ignore[override]
        def now(cls, tz: _dt_module.tzinfo | None = None) -> _dt_module.datetime:
            return frozen.replace(tzinfo=tz) if tz else frozen

        @classmethod  # type: ignore[override]
        def utcnow(cls) -> _dt_module.datetime:
            return frozen

        @classmethod  # type: ignore[override]
        def today(cls) -> _dt_module.datetime:
            return frozen

    class FrozenDate(_dt_module.date):
        """date subclass whose ``today()`` returns a frozen value."""

        @classmethod  # type: ignore[override]
        def today(cls) -> _dt_module.date:
            return frozen_date

    # Replace the classes on the module.
    # Any subsequent ``from datetime import datetime, date`` gets these.
    _dt_module.datetime = FrozenDatetime  # type: ignore[misc]
    _dt_module.date = FrozenDate  # type: ignore[misc]
