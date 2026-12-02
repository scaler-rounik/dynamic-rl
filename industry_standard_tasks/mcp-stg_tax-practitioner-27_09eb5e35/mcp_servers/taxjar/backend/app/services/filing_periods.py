"""Map a recorded filing's pay period to the calendar month(s) it covers.

The per-state Sales Tax Report (``/summary/{state}``) is navigated month-by-month
(period = ``YYYY-MM``), while a recorded :class:`Filing` is tied to a
:class:`PayPeriod` whose display name encodes a schedule-specific window
("May 2026", "Q2 2026", "NY Q4 2025-2026", "Fiscal Year 2025-2026", …).

To make the report's "Sales tax payments made" row reflect recorded filings, we
need to know which ``YYYY-MM`` months a filing's period spans, then sum the
``tax_amount_paid`` of every filing that covers the month being viewed. This
mirrors app.taxjar.com: a "May 2026" Ohio filing of $455 shows as
"Sales tax payments made: $455.00" on the May 2026 report.

Parsing the period NAME (rather than storing a start/end) keeps this a pure,
template-agnostic function that works for any state's schedule and stays correct
if periods are re-seeded.
"""

from __future__ import annotations

import re
from typing import Optional

_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
}

# "May 2026"
_MONTH_RE = re.compile(r"^([A-Za-z]+)\s+(\d{4})$")
# "Q2 2026"
_QUARTER_RE = re.compile(r"^Q([1-4])\s+(\d{4})$")
# "NY Q2 2026"
_NY_QUARTER_RE = re.compile(r"^NY\s+Q([1-3])\s+(\d{4})$")
# "NY Q4 2025-2026" (spans the fiscal-year rollover)
_NY_Q4_RE = re.compile(r"^NY\s+Q4\s+(\d{4})-(\d{4})$")
# "First Half 2026" / "Second Half 2026"
_HALF_RE = re.compile(r"^(First|Second)\s+Half\s+(\d{4})$")
# "Year 2026"
_YEAR_RE = re.compile(r"^Year\s+(\d{4})$")
# "Fiscal Year 2025-2026" (Jul start-year .. Jun end-year)
_FISCAL_RE = re.compile(r"^Fiscal Year\s+(\d{4})-(\d{4})$")


def _months(year: int, start_month: int, count: int) -> set[str]:
    """`count` consecutive ``YYYY-MM`` months starting at (year, start_month)."""
    out: set[str] = set()
    idx = year * 12 + (start_month - 1)
    for i in range(count):
        cur = idx + i
        out.add(f"{cur // 12:04d}-{cur % 12 + 1:02d}")
    return out


def covered_months(period_name: str) -> set[str]:
    """The set of ``YYYY-MM`` months a pay-period name spans.

    Returns an empty set for a name we can't classify, so an unrecognised period
    simply contributes to no month (fails safe — never over-reports).
    """
    name = period_name.strip()

    m = _MONTH_RE.match(name)
    if m and m.group(1).lower() in _MONTHS:
        return {f"{int(m.group(2)):04d}-{_MONTHS[m.group(1).lower()]:02d}"}

    m = _QUARTER_RE.match(name)
    if m:
        q = int(m.group(1))
        return _months(int(m.group(2)), (q - 1) * 3 + 1, 3)

    m = _NY_QUARTER_RE.match(name)
    if m:
        # NY fiscal quarters start in March: Q1=Mar, Q2=Jun, Q3=Sep.
        q = int(m.group(1))
        return _months(int(m.group(2)), 3 + (q - 1) * 3, 3)

    m = _NY_Q4_RE.match(name)
    if m:
        # NY Q4 = Dec (start year) .. Feb (end year).
        return _months(int(m.group(1)), 12, 3)

    m = _HALF_RE.match(name)
    if m:
        start = 1 if m.group(1) == "First" else 7
        return _months(int(m.group(2)), start, 6)

    m = _YEAR_RE.match(name)
    if m:
        return _months(int(m.group(1)), 1, 12)

    m = _FISCAL_RE.match(name)
    if m:
        # Fiscal year runs Jul (start year) .. Jun (end year).
        return _months(int(m.group(1)), 7, 12)

    return set()


def period_covers(period_name: Optional[str], month: str) -> bool:
    """True if a pay-period name covers the given ``YYYY-MM`` month."""
    if not period_name:
        return False
    return month in covered_months(period_name)
