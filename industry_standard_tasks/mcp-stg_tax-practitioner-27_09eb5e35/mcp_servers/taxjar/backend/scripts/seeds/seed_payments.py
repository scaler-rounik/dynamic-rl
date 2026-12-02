"""Seed the Filing History (payments) table.

Pay periods are GENERATED from each nexus state's ``filing_frequency`` via
:mod:`app.services.pay_periods` — the same way app.taxjar.com derives its
Record-a-filing period dropdown — so every seeded state (and any state added
later) gets a correct, populated dropdown automatically, not just CA/TN.

The recorded filings still mirror the reference account 1:1 (CA
"Fiscal Year 2025-2026" $200.00/$20.00, TN "May 2026" $200.00/$0.00, TN
"January 2026" $90.00/$6.00 — totals: $490.00 paid, $26.00 discounts) and are
linked to the generated periods by (state, period-name).

Runs after ``seed_dashboard`` so the NexusState rows already exist.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.models import Filing, NexusState, PayPeriod
from app.models.enums import FilingFrequency, FilingSource
from app.services.pay_periods import generate_periods
from app.services.us_states import DISTRICTS

# state code -> TaxJar district id (from the shared district table).
_DISTRICT_BY_CODE = {code: did for did, code, _name in DISTRICTS}

# Per-state monthly due rule: (due-day of the month AFTER the period, weekend
# shift direction). Most states file by the 20th and roll a weekend deadline
# FORWARD to Monday; Washington files by the 25th (also forward); Florida files
# by the 19th and rolls a weekend deadline BACKWARD to Friday (last business day
# on/before the 19th). Sampled 1:1 from app.taxjar.com.
_DUE_RULE = {"WA": (25, 1), "FL": (19, -1)}
_DEFAULT_DUE_RULE = (20, 1)

# Every state in the Record-a-filing form offers a period dropdown, not just the
# nexus states. States without a stored filing_frequency default to monthly so
# their dropdown is populated (matches the reference, which always lists periods).
_DEFAULT_FREQUENCY = FilingFrequency.monthly

# Recorded filings to seed, keyed by (state, period-name) so they link to the
# generated period rather than a hardcoded id. (state, name, amount, discount, filed_on).
FILINGS = [
    ("CA", "Fiscal Year 2025-2026", Decimal("200.00"), Decimal("20.00"), date(2026, 7, 16)),
]


def clear_payments(db) -> None:
    """Delete filings + pay periods.

    Filings FK-reference ``nexus_state``; on a repeat run they must be cleared
    *before* ``seed_dashboard`` deletes ``NexusState``, or the delete fails under
    enforced foreign keys. Kept separate from ``seed_payments`` so the caller can
    order cleanup ahead of dashboard seeding.
    """
    db.query(Filing).delete()
    db.query(PayPeriod).delete()
    db.flush()


def seed_payments(db) -> None:
    """Generate pay periods for every nexus state, then seed reference filings.

    Assumes filings/pay periods were already cleared via ``clear_payments``.
    """

    print("  → Seeding Filing History (pay periods, filings)...")

    today = date.today()
    states = db.query(NexusState).all()
    # Frequency stored per nexus state; used where available, else the default.
    freq_by_code = {
        ns.state: ns.filing_frequency
        for ns in states
        if ns.filing_frequency is not None
    }

    # (state, period-name) -> PayPeriod, so filings can link by name. Generated
    # for EVERY district (all 50 states + DC + PR), so the form's period dropdown
    # is populated for every state the user can pick — not only nexus states.
    period_by_key: dict[tuple[str, str], PayPeriod] = {}
    total_periods = 0
    for district_id, code, _name in DISTRICTS:
        frequency = freq_by_code.get(code, _DEFAULT_FREQUENCY)
        due_day, weekend = _DUE_RULE.get(code, _DEFAULT_DUE_RULE)
        generated = generate_periods(
            frequency, today, state=code, due_day=due_day, weekend=weekend
        )
        for gp in generated:
            pp = PayPeriod(
                district_id=district_id,
                name=gp.name,
                due_by=gp.due_by,
                completed=False,
                sort_order=gp.sort_order,
            )
            db.add(pp)
            period_by_key[(code, gp.name)] = pp
        total_periods += len(generated)
    db.flush()

    nexus_by_code = {ns.state: ns for ns in states}
    seeded_filings = 0
    for code, period_name, amount, discount, filed_on in FILINGS:
        period = period_by_key.get((code, period_name))
        if period is None:
            # The reference period isn't offered for this state's frequency; skip
            # rather than crash so the seed stays resilient to schedule changes.
            print(f"    ⚠ Skipping filing: no '{period_name}' period for {code}")
            continue
        nexus = nexus_by_code.get(code)
        db.add(
            Filing(
                nexus_state_id=nexus.id if nexus else None,
                state=code,
                district_id=period.district_id,
                pay_period_id=period.id,
                tax_period=period.name,
                due_by=period.due_by,
                tax_amount_paid=amount,
                discount=discount,
                filed_on=filed_on,
                description=None,
                close_period=True,
                source=FilingSource.manual,
            )
        )
        # A recorded, closed filing marks its period completed (matches reference).
        period.completed = True
        seeded_filings += 1

    print(f"    ✓ Seeded {total_periods} pay periods and {seeded_filings} filings")
