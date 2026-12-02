"""The application clock, datetime parsing and the snooze presets of the web UI.

The app runs on a frozen clock (the deployment's configured current date): the backend's
``datetime.utcnow()`` and the browser's ``new Date()`` both return it. "Now" is therefore read
from ``GET /api/health`` rather than from this process's wall clock. Where the browser would
use its local zone (the snooze presets "Tomorrow 08:00", a snooze time typed without an offset,
the date quoted in a reply) the server uses ``MCP_TIMEZONE`` (default UTC, the app's own
display zone).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from mcp.server.fastmcp.exceptions import ToolError

from outlook_mcp import client, config

SNOOZE_PRESETS = ("later_today", "tomorrow", "this_weekend", "next_week")
_PRESET_LABELS = {
    "later_today": "Later today (22:00)",
    "tomorrow": "Tomorrow (08:00)",
    "this_weekend": "This weekend (Saturday 10:00)",
    "next_week": "Next week (Monday 08:00)",
}


def parse_backend_timestamp(value: str | None) -> datetime | None:
    """Parse the ISO strings the backend emits (naive UTC, optionally with ``Z``)."""
    if not value:
        return None
    text = str(value).strip().replace(" ", "T")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def backend_now() -> datetime:
    """The application's current time (UTC), as the backend reports it."""
    health = client.get("/api/health")
    stamp = parse_backend_timestamp(health.get("timestamp") if isinstance(health, dict) else None)
    return stamp or datetime.now(UTC)


def to_js_iso(moment: datetime) -> str:
    """Format like JavaScript's ``Date.prototype.toISOString()`` (UTC, millisecond precision)."""
    utc = moment.astimezone(UTC)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def describe(moment: datetime) -> dict[str, str]:
    """A datetime in both UTC and the configured local zone, for tool results."""
    local = moment.astimezone(config.timezone())
    return {"utc": to_js_iso(moment), "local": local.isoformat(), "timezone": config.timezone_name()}


def _local_now() -> datetime:
    return backend_now().astimezone(config.timezone())


def _js_day(moment: datetime) -> int:
    """JavaScript ``getDay()``: 0 = Sunday ... 6 = Saturday."""
    return (moment.weekday() + 1) % 7


def _at(moment: datetime, hour: int) -> datetime:
    return moment.replace(hour=hour, minute=0, second=0, microsecond=0)


def snooze_preset(name: str) -> datetime:
    """The moment a Snooze menu preset stands for, computed exactly as ``getSnoozeOptions`` does.

    "Later today" is 22:00 today and is only offered before 22:00; "Tomorrow" 08:00 tomorrow;
    "This weekend" 10:00 on the next Saturday; "Next week" 08:00 on the next Monday.
    """
    now = _local_now()
    day = _js_day(now)
    if name == "later_today":
        if now.hour >= 22:
            raise ToolError(
                "The 'later_today' preset is only offered before 22:00 (the workspace's local time is "
                f"{now.strftime('%Y-%m-%d %H:%M')} {config.timezone_name()}). Use 'tomorrow' or give "
                "snooze_date and snooze_time."
            )
        target = _at(now, 22)
    elif name == "tomorrow":
        target = _at(now + timedelta(days=1), 8)
    elif name == "this_weekend":
        target = _at(now + timedelta(days=((6 - day + 7) % 7) or 7), 10)
    elif name == "next_week":
        target = _at(now + timedelta(days=((1 - day + 7) % 7) or 7), 8)
    else:
        raise ToolError(f"Unknown snooze preset '{name}'. Use one of: {', '.join(SNOOZE_PRESETS)}.")
    return target.astimezone(UTC)


def preset_options() -> list[dict[str, str]]:
    """The presets the Snooze menu offers right now, with the moment each stands for."""
    options = []
    for name in SNOOZE_PRESETS:
        try:
            moment = snooze_preset(name)
        except ToolError:
            continue
        options.append({"preset": name, "label": _PRESET_LABELS[name], **describe(moment)})
    return options


def custom_snooze(day: str, time_of_day: str) -> datetime:
    """The moment picked in the "Choose a date" dialog: a calendar date and a time from its list.

    The dialog's time list runs in 30-minute steps (00:00, 00:30 ... 23:30) in local time.
    """
    try:
        picked = date.fromisoformat((day or "").strip())
    except ValueError as exc:
        raise ToolError(f"Argument 'snooze_date' must be a date such as 2026-10-05; got '{day}'.") from exc
    text = (time_of_day or "").strip()
    try:
        hour_text, minute_text = text.split(":")
        hour, minute = int(hour_text), int(minute_text)
    except ValueError as exc:
        raise ToolError(f"Argument 'snooze_time' must be a time such as 08:00 or 14:30; got '{time_of_day}'.") from exc
    if not (0 <= hour <= 23 and minute in (0, 30)):
        raise ToolError(
            "Argument 'snooze_time' must be one of the times the snooze dialog lists: 00:00, 00:30, ... 23:30 "
            f"(every 30 minutes); got '{time_of_day}'."
        )
    local = datetime(picked.year, picked.month, picked.day, hour, minute, tzinfo=config.timezone())
    return local.astimezone(UTC)


def require_future(moment: datetime, argument: str) -> None:
    now = backend_now()
    if moment <= now:
        raise ToolError(
            f"{argument} must be later than the workspace's current time {to_js_iso(now)}; "
            f"got {to_js_iso(moment)}."
        )


_WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
           "October", "November", "December"]


def quote_date(value: str | None) -> str:
    """The "Sent:" date of a reply / forward quote, as the reading pane formats it.

    ``toLocaleDateString('en-US', {weekday:'long', year:'numeric', month:'long', day:'numeric'})``
    followed by ``toLocaleTimeString('en-US', {hour:'numeric', minute:'2-digit', hour12:true})``,
    e.g. ``Wednesday, September 23, 2026 6:16 PM``; a message without a send time uses now.
    """
    moment = parse_backend_timestamp(value) or backend_now()
    local = moment.astimezone(config.timezone())
    hour12 = local.hour % 12 or 12
    meridiem = "AM" if local.hour < 12 else "PM"
    return (
        f"{_WEEKDAYS[local.weekday()]}, {_MONTHS[local.month - 1]} {local.day}, {local.year} "
        f"{hour12}:{local.minute:02d} {meridiem}"
    )
