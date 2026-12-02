"""Payment-schedule change classification for the Edit → Payment schedule screen.

Mirrors app.taxjar.com's server behaviour, reverse-engineered from its
``/account/state_settings/{code}/effective_frequency_date`` validation endpoint
(sampled July 2026, "today" = 2026-07-22). For each chosen effective date the
reference server returns a *snapped* effective date (the start of the period
containing the choice) plus a warning ``message`` when the date is invalid.

Verified rule (schedule = new schedule, ``today`` = frozen current date):

* The effective date always SNAPS to the start of the period that contains it.
* A choice STRICTLY BEFORE today is always VALID and snaps back to its period
  start (a backdate into a past/current period).
* A choice ON OR AFTER today is VALID only when it is itself an exact period
  start; otherwise it is INVALID ("mixed payment schedule scenario") — the
  reference server refuses the subsequent save.

Once valid, immediate vs scheduled is decided by the snapped date:

* snapped start <= the current period's start  → applied IMMEDIATELY
  (``filing_frequency`` changes now);
* snapped start is a future period start        → SCHEDULED on that date.
"""

from __future__ import annotations

from datetime import date
from enum import Enum

from app.models.enums import FilingFrequency

# Month indices (1-based) on which each schedule's periods start. A period start
# is the 1st of one of these months. Matches the frontend PERIOD_START_MONTHS.
_PERIOD_START_MONTHS: dict[FilingFrequency, list[int]] = {
    FilingFrequency.monthly: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
    FilingFrequency.bimonthly: [1, 3, 5, 7, 9, 11],
    FilingFrequency.quarterly: [1, 4, 7, 10],
    FilingFrequency.quarterly_prepay: [1, 4, 7, 10],
    FilingFrequency.semi_annual: [1, 7],
    FilingFrequency.annually: [1],  # calendar year — starts January
    FilingFrequency.fiscal_annual: [7],  # fiscal year — starts July
}


def period_start_containing(schedule: FilingFrequency, on: date) -> date:
    """Start date of the period (for ``schedule``) that contains ``on``."""
    months = _PERIOD_START_MONTHS[schedule]
    start_month = max((m for m in months if m <= on.month), default=None)
    if start_month is None:
        # Before the first start-month this year → roll back to last of prior year.
        return date(on.year - 1, months[-1], 1)
    return date(on.year, start_month, 1)


def is_period_start(schedule: FilingFrequency, on: date) -> bool:
    """True when ``on`` is exactly a period start of ``schedule`` (1st of a
    start-month)."""
    return on.day == 1 and on.month in _PERIOD_START_MONTHS[schedule]


class ScheduleChangeKind(str, Enum):
    IMMEDIATE = "immediate"  # backdated into the current/past period → apply now
    SCHEDULED = "scheduled"  # future period start → apply on that date
    INVALID = "invalid"  # future, non-period-start ("mixed") → server rejects


def classify_schedule_change(
    schedule: FilingFrequency, effective_on: date, today: date
) -> tuple[ScheduleChangeKind, date]:
    """Classify a chosen effective date and return the *snapped* effective date.

    Returns ``(kind, snapped_effective_date)``. For INVALID the snapped date is
    still returned (the reference echoes it), but callers must reject the change.

    Args:
        schedule: the NEW payment schedule being switched to.
        effective_on: the chosen effective date.
        today: reference "now" (frozen date in this app).
    """
    snapped = period_start_containing(schedule, effective_on)

    # A date on-or-after today is only valid when it is itself a period start;
    # any other future date is a "mixed payment schedule" → invalid.
    if effective_on >= today and not is_period_start(schedule, effective_on):
        return ScheduleChangeKind.INVALID, snapped

    current_period_start = period_start_containing(schedule, today)
    if snapped <= current_period_start:
        return ScheduleChangeKind.IMMEDIATE, snapped
    return ScheduleChangeKind.SCHEDULED, snapped
