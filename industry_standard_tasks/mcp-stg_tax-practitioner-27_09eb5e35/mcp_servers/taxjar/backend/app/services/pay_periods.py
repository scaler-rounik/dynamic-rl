"""Filing-period generation, keyed off a state's filing frequency.

Mirrors app.taxjar.com's Record-a-filing period dropdown: the periods a state
offers are derived from its ``filing_frequency`` — they are NOT hand-listed per
state — so any newly added state gets a correct, populated dropdown automatically.

Reference behaviour sampled from app.taxjar.com (July 2026):

* ``monthly``       → 60 periods, "``<Month> <Year>``" (e.g. "June 2026"),
                      newest first, due on the state's monthly due-day of the
                      following month.
* ``fiscal_annual`` → 5 periods, "``Fiscal Year YYYY-YYYY``" (Jul–Jun), no due date.
* ``annually``      → 5 periods, "``Year YYYY``" (calendar), no due date.
* ``semi_annual``   → 10 periods, "``First/Second Half YYYY``".
* ``bimonthly``     → so many periods that two-month windows cover 5 years.
* ``quarterly`` /
  ``quarterly_prepay`` → 20 periods. New York uses its own fiscal quarters
                      ("``NY Q<n> ...``", Mar-based year); every other state uses
                      calendar quarters ("``Q<n> YYYY``").

Each generated period is a :class:`GeneratedPeriod`; ``due_by`` is ``None`` for
schedules the reference leaves without a due date (fiscal/annual).
"""

from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from app.models.enums import FilingFrequency
from app.services.filing_periods import covered_months

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

# How many periods each schedule lists back from the current one (matches the
# reference dropdown lengths).
_HISTORY = {
    FilingFrequency.monthly: 60,
    FilingFrequency.bimonthly: 30,
    FilingFrequency.quarterly: 20,
    FilingFrequency.quarterly_prepay: 20,
    FilingFrequency.semi_annual: 10,
    FilingFrequency.annually: 5,
    FilingFrequency.fiscal_annual: 5,
}


@dataclass(frozen=True)
class GeneratedPeriod:
    """One filing-period option (before it becomes a PayPeriod row)."""

    name: str
    due_by: Optional[date]
    # 0 = current/most-recent period (shown first); increases going back in time.
    sort_order: int


def _add_months(year: int, month: int, delta: int) -> tuple[int, int]:
    """(year, month) shifted by ``delta`` months (month is 1-based)."""
    index = (year * 12 + (month - 1)) + delta
    return index // 12, index % 12 + 1


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """The ``n``-th ``weekday`` (Mon=0) of a month; n=-1 → last such weekday."""
    if n > 0:
        first = date(year, month, 1)
        offset = (weekday - first.weekday()) % 7
        return date(year, month, 1 + offset + (n - 1) * 7)
    last = date(year, month, monthrange(year, month)[1])
    offset = (last.weekday() - weekday) % 7
    return date(year, month, last.day - offset)


def _us_federal_holidays(year: int) -> set[date]:
    """US federal holidays for a year, incl. weekend observance for fixed-date
    ones (Sat → observed Fri, Sun → observed Mon). Enough to match the filing
    deadlines the reference shifts around."""
    holidays: set[date] = set()

    def observed(d: date) -> date:
        if d.weekday() == 5:  # Saturday → Friday
            return d - timedelta(days=1)
        if d.weekday() == 6:  # Sunday → Monday
            return d + timedelta(days=1)
        return d

    # Fixed-date holidays (observed). Juneteenth (Jun 19) is intentionally omitted:
    # the reference does not shift filing deadlines off it (e.g. Florida's
    # "May 2026" stays due Fri 2026-06-19), so including it would create a
    # deviation on a current period.
    for m, day in [(1, 1), (7, 4), (11, 11), (12, 25)]:
        holidays.add(observed(date(year, m, day)))
    # Floating Monday/Thursday holidays.
    holidays.add(_nth_weekday(year, 1, 0, 3))   # MLK Day — 3rd Mon Jan
    holidays.add(_nth_weekday(year, 2, 0, 3))   # Presidents' Day — 3rd Mon Feb
    holidays.add(_nth_weekday(year, 5, 0, -1))  # Memorial Day — last Mon May
    holidays.add(_nth_weekday(year, 9, 0, 1))   # Labor Day — 1st Mon Sep
    holidays.add(_nth_weekday(year, 10, 0, 2))  # Columbus Day — 2nd Mon Oct
    holidays.add(_nth_weekday(year, 11, 3, 4))  # Thanksgiving — 4th Thu Nov
    return holidays


def _adjust_weekend(d: date, direction: int) -> date:
    """Move a due date off weekends AND US federal holidays to a business day.

    ``direction`` +1 rolls forward to the next business day (most states); -1
    rolls back to the previous one (Florida files by the last business day
    on/before the 19th).
    """
    holidays = _us_federal_holidays(d.year) | _us_federal_holidays(d.year + direction)
    while d.weekday() >= 5 or d in holidays:  # 5 = Sat, 6 = Sun
        d += timedelta(days=direction)
    return d


def _next_business_day(d: date) -> date:
    """Roll a weekend date forward to the next business day."""
    return _adjust_weekend(d, 1)


def _due_next_month(
    period_year: int, period_month: int, due_day: int, weekend: int = 1
) -> date:
    """Due date on ``due_day`` of the month AFTER the period, clamped to month end
    and shifted off weekends (``weekend`` +1 = forward, -1 = backward)."""
    year, month = _add_months(period_year, period_month, 1)
    last_day = monthrange(year, month)[1]
    return _adjust_weekend(date(year, month, min(due_day, last_day)), weekend)


def _monthly(
    today: date, count: int, due_day: int, weekend: int = 1
) -> list[GeneratedPeriod]:
    # The dropdown lists CLOSED periods; the in-progress current month is shown
    # separately (current_period) and excluded here — so start one month back.
    periods: list[GeneratedPeriod] = []
    for i in range(count):
        year, month = _add_months(today.year, today.month, -(i + 1))
        periods.append(
            GeneratedPeriod(
                name=f"{MONTH_NAMES[month - 1]} {year}",
                due_by=_due_next_month(year, month, due_day, weekend),
                sort_order=i,
            )
        )
    return periods


def _bimonthly(today: date, count: int, due_day: int) -> list[GeneratedPeriod]:
    # Two-month windows (Jan–Feb, Mar–Apr, …) labelled by the window's END month
    # (Feb, Apr, …). Normalize `today` to an absolute bimonthly index first — like
    # _calendar_quarter/_semi_annual — so windows tile consistently regardless of
    # whether today falls in the first or second month of its window.
    periods: list[GeneratedPeriod] = []
    # Window index within the year: 0 = Jan–Feb (ends Feb), 1 = Mar–Apr, …
    win = (today.month - 1) // 2
    abs_win = today.year * 6 + win
    for i in range(count):
        cur = abs_win - (i + 1)  # skip the in-progress window
        year = cur // 6
        w = cur % 6
        end_month = w * 2 + 2  # Feb, Apr, Jun, Aug, Oct, Dec
        periods.append(
            GeneratedPeriod(
                name=f"{MONTH_NAMES[end_month - 1]} {year}",
                due_by=_due_next_month(year, end_month, due_day),
                sort_order=i,
            )
        )
    return periods


def _calendar_quarter(today: date, count: int, due_day: int) -> list[GeneratedPeriod]:
    periods: list[GeneratedPeriod] = []
    q = (today.month - 1) // 3  # 0..3
    year = today.year
    for i in range(count):
        qi = q - (i + 1)  # skip the in-progress quarter
        cy = year + (qi // 4)
        cq = qi % 4  # 0..3
        end_month = cq * 3 + 3  # Mar/Jun/Sep/Dec
        periods.append(
            GeneratedPeriod(
                name=f"Q{cq + 1} {cy}",
                due_by=_due_next_month(cy, end_month, due_day),
                sort_order=i,
            )
        )
    return periods


def _ny_quarter(today: date, count: int, due_day: int) -> list[GeneratedPeriod]:
    """New York fiscal quarters: the NY sales-tax year runs Mar–Feb.

    Q1 = Mar–May, Q2 = Jun–Aug, Q3 = Sep–Nov, Q4 = Dec–Feb (spans two calendar
    years, hence "NY Q4 YYYY-YYYY"). Named to match app.taxjar.com exactly.
    """
    periods: list[GeneratedPeriod] = []
    # NY quarter index: shift the calendar so March is the start of Q1.
    m = today.month
    ny_q = (m - 3) % 12 // 3  # 0..3 (0=Mar..May)
    # The NY fiscal year label rolls over in March.
    ny_year = today.year if m >= 3 else today.year - 1
    # Absolute quarter counter from a fixed origin so we can walk backwards.
    abs_q = ny_year * 4 + ny_q
    for i in range(count):
        cur = abs_q - (i + 1)  # skip the in-progress quarter
        fy = cur // 4
        qn = cur % 4  # 0..3
        # Q4 (qn==3, Dec–Feb) spans fy..fy+1.
        if qn == 3:
            name = f"NY Q4 {fy}-{fy + 1}"
            end_year, end_month = fy + 1, 2  # ends February
        else:
            name = f"NY Q{qn + 1} {fy}"
            # Q1 ends May, Q2 ends Aug, Q3 ends Nov.
            end_year, end_month = fy, (qn + 1) * 3 + 2
        periods.append(
            GeneratedPeriod(
                name=name,
                due_by=_due_next_month(end_year, end_month, due_day),
                sort_order=i,
            )
        )
    return periods


def _fiscal_annual(today: date, count: int) -> list[GeneratedPeriod]:
    # Fiscal year runs Jul (year-1 label start) .. Jun. Current FY is the one
    # containing `today`: if month >= 7 it's today.year..+1, else -1..today.year.
    start_year = today.year if today.month >= 7 else today.year - 1
    periods: list[GeneratedPeriod] = []
    for i in range(count):
        sy = start_year - (i + 1)  # skip the in-progress fiscal year
        # The fiscal-year return is due July 31 of the END year (weekend-adjusted),
        # e.g. "Fiscal Year 2025-2026" → 2026-07-31; "…2021-2022" → 2022-08-01.
        due = _next_business_day(date(sy + 1, 7, 31))
        periods.append(
            GeneratedPeriod(name=f"Fiscal Year {sy}-{sy + 1}", due_by=due, sort_order=i)
        )
    return periods


def _annually(today: date, count: int, due_day: int) -> list[GeneratedPeriod]:
    periods: list[GeneratedPeriod] = []
    for i in range(count):
        # Skip the in-progress calendar year (shown separately as current_period).
        year = today.year - (i + 1)
        # Annual returns are due in April of the FOLLOWING year (weekend-adjusted),
        # matching the reference (e.g. "Year 2025" → 2026-04-20).
        due = _next_business_day(date(year + 1, 4, due_day))
        periods.append(
            GeneratedPeriod(name=f"Year {year}", due_by=due, sort_order=i)
        )
    return periods


def _semi_annual(today: date, count: int, due_day: int) -> list[GeneratedPeriod]:
    periods: list[GeneratedPeriod] = []
    half = 0 if today.month <= 6 else 1  # 0 = first half, 1 = second half
    abs_half = today.year * 2 + half
    for i in range(count):
        cur = abs_half - (i + 1)  # skip the in-progress half
        cy = cur // 2
        h = cur % 2
        label = "First Half" if h == 0 else "Second Half"
        end_month = 6 if h == 0 else 12
        periods.append(
            GeneratedPeriod(
                name=f"{label} {cy}",
                due_by=_due_next_month(cy, end_month, due_day),
                sort_order=i,
            )
        )
    return periods


def generate_periods(
    frequency: FilingFrequency,
    today: date,
    *,
    state: str = "",
    due_day: int = 20,
    weekend: int = 1,
) -> list[GeneratedPeriod]:
    """Filing periods a state offers, newest first (``sort_order`` 0 = current).

    ``today`` anchors "the current period"; ``due_day`` is the state's monthly
    due-day (ignored by fiscal/annual schedules, which have no due date).
    ``weekend`` sets the weekend-shift direction (+1 forward, -1 backward — e.g.
    Florida files by the last business day on/before the 19th). New York is
    detected by ``state == "NY"`` for its fiscal-quarter naming.
    """
    count = _HISTORY.get(frequency, 12)
    if frequency == FilingFrequency.monthly:
        return _monthly(today, count, due_day, weekend)
    if frequency == FilingFrequency.bimonthly:
        return _bimonthly(today, count, due_day)
    if frequency in (FilingFrequency.quarterly, FilingFrequency.quarterly_prepay):
        if state.upper() == "NY":
            return _ny_quarter(today, count, due_day)
        return _calendar_quarter(today, count, due_day)
    if frequency == FilingFrequency.semi_annual:
        return _semi_annual(today, count, due_day)
    if frequency == FilingFrequency.fiscal_annual:
        return _fiscal_annual(today, count)
    if frequency == FilingFrequency.annually:
        return _annually(today, count, due_day)
    # Every FilingFrequency member is handled above. Fail loudly if a new one is
    # added without a generator, rather than silently emitting monthly periods.
    raise ValueError(f"Unhandled filing frequency: {frequency!r}")


# Per-state monthly due rule: (due-day of the month AFTER the period, weekend
# shift direction). Mirrors seed_payments so on-demand future periods match the
# seeded ones exactly. Most states: 20th, roll forward; WA 25th; FL 19th back.
MONTHLY_DUE_RULE: dict[str, tuple[int, int]] = {"WA": (25, 1), "FL": (19, -1)}
DEFAULT_DUE_RULE = (20, 1)


def _period_at_offset(
    frequency: FilingFrequency,
    state: str,
    today: date,
    offset: int,
    due_day: int,
    weekend: int,
) -> GeneratedPeriod:
    """The single period ``offset`` steps forward from the CURRENT (in-progress)
    period — ``offset`` 0 = the period covering ``today``, 1 = the next one, …

    The backward generators above skip the in-progress period (they start at
    ``i + 1``); this walks forward INCLUDING it, so we can materialise the
    current + future periods the Sales Tax Report can navigate to but the
    past-anchored seed never created. ``sort_order`` is left at 0 here; the
    caller assigns final ordering.
    """
    if frequency == FilingFrequency.monthly:
        year, month = _add_months(today.year, today.month, offset)
        return GeneratedPeriod(
            name=f"{MONTH_NAMES[month - 1]} {year}",
            due_by=_due_next_month(year, month, due_day, weekend),
            sort_order=0,
        )
    if frequency == FilingFrequency.bimonthly:
        win = (today.month - 1) // 2
        cur = (today.year * 6 + win) + offset
        year, w = cur // 6, cur % 6
        end_month = w * 2 + 2
        return GeneratedPeriod(
            name=f"{MONTH_NAMES[end_month - 1]} {year}",
            due_by=_due_next_month(year, end_month, due_day),
            sort_order=0,
        )
    if frequency in (FilingFrequency.quarterly, FilingFrequency.quarterly_prepay):
        if state.upper() == "NY":
            m = today.month
            ny_q = (m - 3) % 12 // 3
            ny_year = today.year if m >= 3 else today.year - 1
            cur = (ny_year * 4 + ny_q) + offset
            fy, qn = cur // 4, cur % 4
            if qn == 3:  # Q4 spans Dec..Feb of fy..fy+1
                return GeneratedPeriod(
                    name=f"NY Q4 {fy}-{fy + 1}",
                    due_by=_due_next_month(fy + 1, 2, due_day),
                    sort_order=0,
                )
            end_month = (qn + 1) * 3 + 2  # Q1→May, Q2→Aug, Q3→Nov
            return GeneratedPeriod(
                name=f"NY Q{qn + 1} {fy}",
                due_by=_due_next_month(fy, end_month, due_day),
                sort_order=0,
            )
        q = (today.month - 1) // 3
        cur = (today.year * 4 + q) + offset
        cy, cq = cur // 4, cur % 4
        end_month = cq * 3 + 3
        return GeneratedPeriod(
            name=f"Q{cq + 1} {cy}",
            due_by=_due_next_month(cy, end_month, due_day),
            sort_order=0,
        )
    if frequency == FilingFrequency.semi_annual:
        half = 0 if today.month <= 6 else 1
        cur = (today.year * 2 + half) + offset
        cy, h = cur // 2, cur % 2
        label = "First Half" if h == 0 else "Second Half"
        end_month = 6 if h == 0 else 12
        return GeneratedPeriod(
            name=f"{label} {cy}",
            due_by=_due_next_month(cy, end_month, due_day),
            sort_order=0,
        )
    if frequency == FilingFrequency.fiscal_annual:
        start_year = today.year if today.month >= 7 else today.year - 1
        sy = start_year + offset
        return GeneratedPeriod(
            name=f"Fiscal Year {sy}-{sy + 1}",
            due_by=_next_business_day(date(sy + 1, 7, 31)),
            sort_order=0,
        )
    if frequency == FilingFrequency.annually:
        year = today.year + offset
        return GeneratedPeriod(
            name=f"Year {year}",
            due_by=_next_business_day(date(year + 1, 4, due_day)),
            sort_order=0,
        )
    raise ValueError(f"Unhandled filing frequency: {frequency!r}")


def future_periods(
    frequency: FilingFrequency,
    state: str,
    through: str,
    today: date,
    *,
    due_day: int = 20,
    weekend: int = 1,
) -> list[GeneratedPeriod]:
    """Every period from the CURRENT (in-progress) one forward through the period
    covering ``through`` ("YYYY-MM"), for ANY frequency, newest last.

    The seed anchors periods to ``today`` and only lists CLOSED ones going back,
    so both the in-progress period and any future period the user navigated to on
    the Sales Tax Report have no row. This walks forward from offset 0 (the
    current period) until we pass ``through``, materialising the gap so
    Record-a-filing can offer (and lock to) that period — matching the reference,
    which offers e.g. "NY Q2 2026" while July 2026 is in progress.

    ``sort_order`` is negative and DESCENDING toward 0 so these sort ABOVE the
    current-period rows (>= 0) in ascending order — newest at the very top.
    """
    out: list[GeneratedPeriod] = []
    offset = 0
    # Cap the walk so a malformed/distant ``through`` can't spin: each frequency
    # steps at least one calendar month, so the number of steps to any month is
    # bounded by the month gap. Reuse MAX_FUTURE_MONTHS-style safety via a hard cap.
    while offset < 240:
        gp = _period_at_offset(frequency, state, today, offset, due_day, weekend)
        out.append(gp)
        if through in covered_months(gp.name):
            break
        offset += 1
    else:  # through never landed inside a generated period (out of horizon)
        return []
    n = len(out)
    # oldest generated period (offset 0, the current one) → closest to 0, so it
    # ranks just above sort_order 0; newest (last, matching ``through``) → most
    # negative, so it ranks at the very top.
    return [
        GeneratedPeriod(name=gp.name, due_by=gp.due_by, sort_order=-(i + 1))
        for i, gp in enumerate(out)
    ]
