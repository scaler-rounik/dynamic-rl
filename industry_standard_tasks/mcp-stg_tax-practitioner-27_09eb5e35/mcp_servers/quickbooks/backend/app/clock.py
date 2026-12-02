"""Single source of "now" for the application.

Reads ``settings.current_date`` (``RL_ENV_CURRENT_DATE`` env var, else
``current_date`` in app.config, else the real system clock). Prefer these
helpers over ``datetime.now()`` / ``date.today()`` so the source of truth is
visible at the call site.

``app.datetime_override`` additionally freezes the stdlib clock at startup, so
the two agree; these helpers work even without that patch applied.
"""

from __future__ import annotations

from datetime import date, datetime

from app.config import get_settings


def now() -> datetime:
    """Current timestamp, or the configured frozen one."""
    configured = get_settings().current_date
    if not configured:
        return datetime.now()
    return datetime.fromisoformat(configured.replace("Z", "+00:00")).replace(tzinfo=None)


def today() -> date:
    """Current date, or the configured frozen one."""
    return now().date()
