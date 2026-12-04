"""Generating values that look like a clone's own: ids, timestamps and date labels in the observed format.

Everything takes an explicit `random.Random` and an explicit time, so output is seeded and replayable.
"""

from __future__ import annotations

import datetime as dt
import random
import re
import string
import uuid
from typing import Any

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)


def seeded_uuid(rng: random.Random) -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def common_prefix(examples: list[str]) -> str:
    if not examples:
        return ""
    first, last = min(examples), max(examples)
    n = 0
    while n < min(len(first), len(last)) and first[n] == last[n]:
        n += 1
    return first[:n]


def new_id_like(examples: list[Any], rng: random.Random, extra: int = 0) -> Any:
    """A fresh id shaped like the examples: int -> caller uses max+1; uuid -> seeded uuid; else same char classes."""
    sample = [e for e in examples if e is not None]
    if not sample or all(isinstance(e, int) for e in sample):
        raise ValueError("integer ids are allocated as max+1 by the caller")
    texts = [str(e) for e in sample]
    ex = texts[0]
    if UUID_RE.match(ex):
        return seeded_uuid(rng)
    m = re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", ex, re.I)
    if m:  # prefix + uuid, e.g. app_<uuid>
        return ex[:m.start()] + seeded_uuid(rng) + ex[m.end():]
    # Keep only a prefix of letters/separators: shared digits (e.g. ids M1, M2 -> prefix "M") are not prefix.
    prefix = re.match(r"^[^0-9]*", common_prefix(texts)).group(0) if len(texts) > 1 else ""
    body = []
    for ch in ex[len(prefix):]:
        if ch.isdigit():
            body.append(rng.choice(string.digits))
        elif ch.isupper():
            body.append(rng.choice(string.ascii_uppercase))
        elif ch.islower():
            body.append(rng.choice(string.ascii_lowercase))
        else:
            body.append(ch)
    tail = body[-1] if body else "0"
    pool = string.digits if tail.isdigit() else string.ascii_uppercase if tail.isupper() else string.ascii_lowercase
    return prefix + "".join(body) + "".join(rng.choice(pool) for _ in range(extra))


# ── timestamps ─────────────────────────────────────────────────────────────

_FORMATS = [
    ("%Y-%m-%d %H:%M:%S.%f", re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{6}$")),
    ("%Y-%m-%d %H:%M:%S", re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")),
    ("%Y-%m-%dT%H:%M:%S.%fZ", re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$")),
    ("%Y-%m-%dT%H:%M:%S.%f", re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}$")),
    ("iso_ms_z", re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")),
    ("%Y-%m-%dT%H:%M:%SZ", re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")),
    ("%Y-%m-%dT%H:%M:%S%z", re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$")),
    ("%Y-%m-%dT%H:%M:%S", re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")),
    ("%Y-%m-%d", re.compile(r"^\d{4}-\d{2}-\d{2}$")),
    ("%H:%M:%S.%f", re.compile(r"^\d{2}:\d{2}:\d{2}\.\d{6}$")),
    ("%H:%M:%S", re.compile(r"^\d{2}:\d{2}:\d{2}$")),
    ("epoch_us_str", re.compile(r"^\d{10}\.\d{6}$")),   # Slack-style ts
]


def time_format(example: Any) -> str | None:
    """The format of a stored time value: a strftime pattern, or epoch_s / epoch_ms / epoch_us_str / iso_ms_z."""
    if isinstance(example, (int, float)) and not isinstance(example, bool):
        if 1e9 <= example < 1e10:
            return "epoch_s"
        if 1e12 <= example < 1e13:
            return "epoch_ms"
        return None
    if not isinstance(example, str):
        return None
    for fmt, pat in _FORMATS:
        if pat.match(example):
            return fmt
    return None


def format_time(when: dt.datetime, fmt: str) -> Any:
    """`when` is aware UTC."""
    when = when.astimezone(dt.timezone.utc)
    if fmt == "epoch_s":
        return int(when.timestamp())
    if fmt == "epoch_ms":
        return int(when.timestamp() * 1000)
    if fmt == "epoch_us_str":
        return f"{when.timestamp():.6f}"
    if fmt == "iso_ms_z":
        return when.strftime("%Y-%m-%dT%H:%M:%S.") + f"{when.microsecond // 1000:03d}Z"
    if fmt.endswith("%z"):
        return when.isoformat(timespec="seconds")
    return when.replace(tzinfo=None).strftime(fmt)


def parse_time(value: Any) -> dt.datetime | None:
    fmt = time_format(value)
    if fmt is None:
        return None
    if fmt == "epoch_s":
        return dt.datetime.fromtimestamp(value, dt.timezone.utc)
    if fmt == "epoch_ms":
        return dt.datetime.fromtimestamp(value / 1000, dt.timezone.utc)
    if fmt == "epoch_us_str":
        return dt.datetime.fromtimestamp(float(value), dt.timezone.utc)
    text = str(value).replace("Z", "+00:00")
    if fmt.startswith("%H"):
        return None
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)


# ── human date labels (e.g. "July 21, 2026" next to review_date) ───────────

_LABEL_PATTERNS = ["{B} {d}, {Y}", "{b} {d}, {Y}", "{B} {dd}, {Y}", "{b} {dd}, {Y}", "{m}/{d}/{Y}",
                   "{mm}/{dd}/{Y}", "{B} {Y}", "{b} {Y}", "{A}, {B} {d}"]


def _render(pattern: str, when: dt.date) -> str:
    return pattern.format(B=when.strftime("%B"), b=when.strftime("%b"), A=when.strftime("%A"), d=when.day,
                          dd=f"{when.day:02d}", m=when.month, mm=f"{when.month:02d}", Y=when.year)


def label_pattern(label: Any, when: dt.datetime | None) -> str | None:
    """Which human pattern renders `when` as `label` (so a new row's label can follow its new date)."""
    if not isinstance(label, str) or when is None:
        return None
    for p in _LABEL_PATTERNS:
        if _render(p, when.date()) == label:
            return p
    return None


def render_label(pattern: str, when: dt.datetime) -> str:
    return _render(pattern, when.date())


# ── money stored as text ("$20.94", "€1,234.50", "12.00 USD") ────────────────
MONEY_TEXT = re.compile(r"^(?P<pre>[^\d\-+]{0,4})(?P<num>-?\d{1,3}(?:,\d{3})*(?:\.\d+)?|-?\d+(?:\.\d+)?)"
                        r"(?P<post>\s?[A-Za-z$€£¥]{0,4})$")


def parse_money_text(value: Any) -> tuple[float, dict[str, Any]] | None:
    """("$20.94") -> (20.94, its format); None when the text is not a money amount."""
    if not isinstance(value, str):
        return None
    m = MONEY_TEXT.match(value.strip())
    if not m or not any(ch.isdigit() for ch in m.group("num")):
        return None
    num = m.group("num")
    fmt = {"pre": m.group("pre"), "post": m.group("post"), "comma": "," in num,
           "decimals": len(num.split(".")[1]) if "." in num else 0}
    return float(num.replace(",", "")), fmt


def format_money_text(amount: float, fmt: dict[str, Any]) -> str:
    """The amount in the same format the value had ("$21.62", "1,234.50 USD")."""
    d = int(fmt.get("decimals") or 0)
    body = f"{amount:,.{d}f}" if fmt.get("comma") else f"{amount:.{d}f}"
    return f"{fmt.get('pre') or ''}{body}{fmt.get('post') or ''}"
