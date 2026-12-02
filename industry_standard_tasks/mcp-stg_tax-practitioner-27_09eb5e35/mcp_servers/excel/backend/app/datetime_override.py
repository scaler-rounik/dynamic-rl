"""Monkey-patch the datetime clock to return a configurable frozen date.

Import and call ``apply_datetime_override()`` once at app startup, **before**
any route or model modules are imported. When *current_date_iso* is non-empty,
every subsequent ``from datetime import datetime`` receives a subclass whose
``utcnow()``, ``now()`` and ``today()`` all return the frozen timestamp.
"""

from __future__ import annotations

import datetime as _dt_module

_UTC = _dt_module.timezone.utc


def apply_datetime_override(current_date_iso: str) -> None:
    """Replace ``datetime.datetime`` with a subclass that freezes the clock.

    Must be called **before** other application modules import ``datetime``:
    a module that binds ``datetime.now`` at import time — every SQLAlchemy
    ``default=`` factory does — keeps whatever it captured.

    Args:
        current_date_iso: ISO 8601 string, e.g. ``"2025-09-15T00:00:00Z"``.
                          Empty string means "do nothing, use real time".
    """
    if not current_date_iso:
        return

    real_datetime = _dt_module.datetime

    # Normalise timezone suffix so fromisoformat can parse it
    clean = current_date_iso.replace("Z", "+00:00")
    frozen = real_datetime.fromisoformat(clean).replace(tzinfo=None)  # naive UTC

    class FrozenDatetimeMeta(type):
        # So isinstance(plain_datetime, FrozenDatetime) is True. Once this module
        # has run, `datetime.datetime` IS FrozenDatetime, so SQLAlchemy's SQLite
        # binder type-checks against it — and any value produced by arithmetic is a
        # plain datetime. Without this, the binder mistakes those for bare dates and
        # truncates the time out of them on the way into the database.
        def __instancecheck__(cls, instance: object) -> bool:
            return isinstance(instance, real_datetime)

    class FrozenDatetime(real_datetime, metaclass=FrozenDatetimeMeta):  # type: ignore[valid-type,misc]
        """datetime subclass that returns a frozen value from the clock methods."""

        @classmethod  # type: ignore[override]
        def utcnow(cls) -> _dt_module.datetime:
            return frozen

        @classmethod  # type: ignore[override]
        def now(cls, tz: _dt_module.tzinfo | None = None) -> _dt_module.datetime:
            # Keep the real contract: naive LOCAL time when tz is None, aware in tz
            # otherwise. Returning a naive value for an aware call raises at the
            # first comparison instead of degrading quietly.
            aware = frozen.replace(tzinfo=_UTC)
            if tz is None:
                return aware.astimezone().replace(tzinfo=None)
            return aware.astimezone(tz)

        @classmethod  # type: ignore[override]
        def today(cls) -> _dt_module.datetime:
            # CPython implements today() separately from now(), so overriding
            # now() alone does not reach it.
            return cls.now()

    # Replace the datetime class on the module.
    # Any subsequent ``from datetime import datetime`` gets FrozenDatetime.
    _dt_module.datetime = FrozenDatetime  # type: ignore[misc]
