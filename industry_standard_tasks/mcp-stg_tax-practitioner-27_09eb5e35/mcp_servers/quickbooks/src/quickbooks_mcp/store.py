"""Reads of app data, all through the backend's public HTTP routes.

Nothing here opens a database file or sends a credential. A record type is read the
way the web UI reads it: a list route for discovery, a detail route for the full
record with the related lists shown under it.

* ``fetch``          cached ``GET /api<path>`` (five seconds; every write drops the cache)
* ``today``          the app's own current date (``GET /api/clock``), not the machine's clock
* ``current_user``   the app's signed-in user (``GET /api/session``)
* ``paginate``       search / filter / sort / page over rows already fetched
"""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from typing import Any

from mcp.server.fastmcp.exceptions import ToolError

from quickbooks_mcp import client

MAX_LIMIT = 200
_TTL = 5.0
_cache: dict[tuple[str, tuple[tuple[str, Any], ...]], tuple[float, Any]] = {}


def invalidate() -> None:
    """Forget every cached read (called after each write)."""
    _cache.clear()


client.on_write(invalidate)


async def fetch(path: str, *, missing_ok: bool = False, **params: Any) -> Any:
    """Cached ``GET /api<path>``."""
    clean = tuple(sorted((key, value) for key, value in params.items() if value is not None))
    key = (path, clean)
    hit = _cache.get(key)
    now = time.monotonic()
    if hit is not None and hit[0] > now:
        return hit[1]
    data = await client.request("GET", path, params=dict(clean), missing_ok=missing_ok)
    _cache[key] = (time.monotonic() + _TTL, data)
    return data


async def fetch_rows(path: str, key: str, **params: Any) -> list[dict[str, Any]]:
    """The list under ``key`` of a list route's body (or the body itself when it is a list)."""
    data = await fetch(path, **params)
    rows = data.get(key) if isinstance(data, dict) else data
    return [dict(row) for row in rows] if isinstance(rows, list) else []


# ── who is signed in, and what day it is ─────────────────────────────────
async def current_user() -> dict[str, Any]:
    """The app's signed-in user, as the backend reports it."""
    data = await fetch("/session")
    user = (data or {}).get("user") if isinstance(data, dict) else None
    if not isinstance(user, dict) or user.get("id") in (None, ""):
        raise ToolError("The backend did not report a signed-in user (GET /api/session).")
    return {**user, "features": (data or {}).get("features") or {}}


_today_gate: tuple[asyncio.AbstractEventLoop, asyncio.Lock] | None = None


def _today_lock() -> asyncio.Lock:
    """One lock per event loop (a server has one): a burst of calls asks the backend for the date once."""
    global _today_gate
    loop = asyncio.get_running_loop()
    if _today_gate is None or _today_gate[0] is not loop:
        _today_gate = (loop, asyncio.Lock())
    return _today_gate[1]


async def clock() -> dict[str, Any]:
    async with _today_lock():
        data = await fetch("/clock")
    return data if isinstance(data, dict) else {}


async def today() -> date:
    """The app's "today": the (frozen) date the backend and the UI both use."""
    data = await clock()
    text = str(data.get("today") or data.get("reference_current_timestamp") or "")
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        raise ToolError("The backend did not report its current date (GET /api/clock).") from None


async def today_iso() -> str:
    return (await today()).isoformat()


# ── dates ────────────────────────────────────────────────────────────────
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_US = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


def iso_date(value: str | None, arg: str) -> str | None:
    """Validate a 'YYYY-MM-DD' input; None stays None. A tool error names the argument."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    match = _US.match(text)
    if match:
        month, day, year = (int(part) for part in match.groups())
        text = f"{year:04d}-{month:02d}-{day:02d}"
    if not _ISO.match(text):
        raise ToolError(f"Argument '{arg}' must be a date written YYYY-MM-DD (got {value!r}).")
    try:
        date.fromisoformat(text)
    except ValueError:
        raise ToolError(f"Argument '{arg}' is not a real calendar date (got {value!r}).") from None
    return text


def us_date(iso: str) -> str:
    """'YYYY-MM-DD' -> 'MM/DD/YYYY' (the text some of the app's forms store)."""
    parsed = date.fromisoformat(iso)
    return f"{parsed.month:02d}/{parsed.day:02d}/{parsed.year}"


def add_days(iso: str, days: int) -> str:
    return (date.fromisoformat(iso) + timedelta(days=days)).isoformat()


def as_date(value: Any) -> date | None:
    """A stored date ('YYYY-MM-DD', 'YYYY-MM-DD hh:mm:ss' or 'MM/DD/YYYY') as a date, else None."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    match = _US.match(text)
    if match:
        month, day, year = (int(part) for part in match.groups())
        try:
            return date(year, month, day)
        except ValueError:
            return None
    try:
        return datetime.fromisoformat(text[:19].replace("T", " ")).date() if len(text) > 10 else date.fromisoformat(text)
    except ValueError:
        return None


# ── search / filter / sort / page over fetched rows ──────────────────────
def _sort_key(value: Any) -> tuple[int, Any]:
    if value is None:
        return (0, "")
    if isinstance(value, bool):
        return (1, int(value))
    if isinstance(value, (int, float)):
        return (1, value)
    text = str(value)
    parsed = as_date(text) if (_US.match(text) or _ISO.match(text[:10])) else None
    if parsed is not None:
        return (2, parsed.isoformat())
    return (2, text.lower())


def _same_value(actual: Any, wanted: Any) -> bool:
    """Equality for a list filter; text is compared without regard to case or surrounding spaces."""
    if isinstance(actual, str) and isinstance(wanted, str):
        return actual.strip().lower() == wanted.strip().lower()
    if isinstance(wanted, bool):
        return bool(actual) == wanted
    return actual == wanted


def sort_rows(rows: list[dict[str, Any]], order_by: str) -> list[dict[str, Any]]:
    """Sort by 'column [DESC], column ...' (missing values first, text case-insensitively)."""
    ordered = list(rows)
    for part in reversed([p.strip() for p in order_by.split(",") if p.strip()]):
        column, _, direction = part.partition(" ")
        ordered.sort(key=lambda row: _sort_key(row.get(column)), reverse=direction.strip().upper() == "DESC")
    return ordered


def check_page(limit: int, offset: int) -> None:
    if limit < 1 or limit > MAX_LIMIT:
        raise ToolError(f"Argument 'limit' must be between 1 and {MAX_LIMIT} (got {limit}).")
    if offset < 0:
        raise ToolError(f"Argument 'offset' must be 0 or greater (got {offset}).")


def paginate(
    rows: list[dict[str, Any]],
    *,
    search: str | None = None,
    search_columns: Iterable[str] = (),
    filters: dict[str, Any] | None = None,
    where: Callable[[dict[str, Any]], bool] | None = None,
    order_by: str | None = None,
    select: Iterable[str] | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Filtered, sorted page of rows.

    ``filters`` are equality tests (``None`` values are skipped; text is compared without
    regard to case); ``search`` is a case-insensitive substring match across
    ``search_columns``. Null cells are left out of the rows returned. When nothing is left
    and a text filter names a value no row of the list has, the result carries a ``note``
    listing the values the list does have, so a mistyped status is not read as "there are none".
    """
    check_page(limit, offset)
    wanted = {key: value for key, value in (filters or {}).items() if value is not None}
    needle = (search or "").strip().lower()
    columns = tuple(search_columns)
    kept: list[dict[str, Any]] = []
    for row in rows:
        if any(not _same_value(row.get(key), value) for key, value in wanted.items()):
            continue
        if needle and not any(needle in str(row.get(column) or "").lower() for column in columns):
            continue
        if where is not None and not where(row):
            continue
        kept.append(row)
    if order_by:
        kept = sort_rows(kept, order_by)
    page = kept[offset:offset + limit]
    # Empty cells are left out of list rows: a key that is absent is a field with no value.
    names = tuple(select) if select is not None else None
    page = [{name: row[name] for name in (row if names is None else names) if row.get(name) is not None} for row in page]
    result: dict[str, Any] = {
        "total": len(kept),
        "count": len(page),
        "offset": offset,
        "limit": limit,
        "has_more": offset + len(page) < len(kept),
        "items": page,
    }
    if not kept and rows:
        notes = [_absent_value_note(rows, key, value) for key, value in wanted.items() if isinstance(value, str)]
        notes = [note for note in notes if note]
        if notes:
            result["note"] = " ".join(notes)
    return result


def _absent_value_note(rows: list[dict[str, Any]], key: str, value: str) -> str | None:
    present = sorted({str(row.get(key)) for row in rows if row.get(key) not in (None, "")})
    if any(_same_value(item, value) for item in present):
        return None
    shown = ", ".join(repr(item) for item in present[:15]) or "(none)"
    more = f" and {len(present) - 15} more" if len(present) > 15 else ""
    return f"No row of this list has {key} {value!r}; the values it has are: {shown}{more}."
