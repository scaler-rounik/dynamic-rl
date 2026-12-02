"""Seed account CONFIG for the dashboard: which states have nexus, filing
frequency/due dates, AutoFile enrollment, and economic-nexus evaluation.

Monetary values are NOT hardcoded here — all $ figures (tiles, YTD, tooltip,
summary) are derived from the CSVs in seed_summary. Economic-nexus sales are
also derived from the CSV per-state gross (vs a statutory threshold).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

from app.models.enums import (
    EconomicNexusStatus,
    FilingFrequency,
    TaxSource,
)
from app.models.nexus import AutofileEnrollment, EconomicNexusResult, NexusState
from scripts.seeds.csv_data import load_aggregation

# Only the six states backed by the numbered CSV imports
# (taxjar_import[.|_01..10].csv) are seeded. States that previously came from the
# now-removed extra CSVs (HI/NC/TN and the template-QA set) are intentionally
# dropped so the app never shows empty $0 shells.
# (state, frequency, next_filing_due, is_collecting, established_on, api_enabled)
NEXUS_ROWS = [
    ("FL", FilingFrequency.monthly, date(2026, 7, 17), True, None, False),
    ("TX", FilingFrequency.monthly, date(2026, 7, 20), True, None, False),
    ("CO", FilingFrequency.monthly, date(2026, 7, 20), True, None, False),
    ("WA", FilingFrequency.monthly, date(2026, 7, 27), True, None, False),
    ("NY", FilingFrequency.quarterly, date(2026, 9, 21), True, None, False),
    # California uses the fiscal-annual schedule shown on the state overview and
    # is the only state with API calculations enabled + a destination sourcing choice.
    ("CA", FilingFrequency.fiscal_annual, date(2027, 8, 2), True, date(2026, 7, 8), True),
    # "States where you may have nexus, but are not collecting" (dashboard section
    # 2): has_nexus=True but is_collecting=False. They have no CSV transactions, so
    # their Expected due is $0.00 — matching app.taxjar.com, whose not-collecting
    # tiles render at "Expected Sales Tax Due $0.00". Newly added states (Add State
    # form) also land here until collection is turned on.
    ("AZ", FilingFrequency.monthly, date(2026, 7, 30), False, None, False),
    ("ID", FilingFrequency.monthly, date(2026, 8, 20), False, None, False),
    ("NV", FilingFrequency.monthly, date(2026, 8, 20), False, None, False),
]

# Statutory economic-nexus thresholds (config, not transaction data).
# NY is intentionally excluded from economic-nexus evaluation for this account
# to match the reference (which surfaces only CA + WA as met, TN approaching).
ENUS_THRESHOLD = {
    "CA": Decimal("500000"), "TX": Decimal("500000"),
    "WA": Decimal("100000"), "CO": Decimal("100000"), "FL": Decimal("100000"),
}
APPROACHING_FLOOR = Decimal("0.75")

# States that tax shipping/freight — surfaced as the "TAX" truck glyph in reports.
SHIPPING_TAXABLE_STATES = {"WA", "NY", "TX"}

# Per-state registration settings shown on the state overview screen.
# (business_name, state_tax_id, license_type, license_effective_on, tax_source, shipping_taxable)
STATE_SETTINGS: dict[str, dict] = {
    "CA": dict(
        business_name="My business my rules",
        state_tax_id="3339991",
        license_type="Sales Tax",
        license_effective_on=None,
        tax_source=TaxSource.destination,
        shipping_taxable=False,
    ),
}


# The per-state template-QA states were seeded from the now-removed extra CSVs
# (template_states / more_states / mo_ks). With those files gone, no config-only
# states are seeded — only the six numbered-CSV states above.
TEMPLATE_QA_STATES: list[tuple] = []


def seed_dashboard(db):
    """Seed nexus config, AutoFile enrollment, and CSV-derived economic nexus."""

    print("  → Seeding Dashboard config (nexus states, AutoFile, economic nexus)...")

    for model in (AutofileEnrollment, EconomicNexusResult, NexusState):
        db.query(model).delete()
    db.flush()

    states: dict[str, NexusState] = {}
    for code, frequency, due, collecting, established, api_enabled in NEXUS_ROWS:
        ns = NexusState(
            state=code,
            has_nexus=True,
            established_on=established,
            filing_frequency=frequency,
            api_enabled=api_enabled,
            is_collecting=collecting,
            shipping_taxable=code in SHIPPING_TAXABLE_STATES,
            next_filing_due=due,
            autofile_enrolled=False,
        )
        for field, value in STATE_SETTINGS.get(code, {}).items():
            setattr(ns, field, value)
        db.add(ns)
        states[code] = ns

    # Register the template-QA states so their summary pages resolve. Data for
    # them is seeded from taxjar_import_template_states.csv via seed_summary.
    for code, freq, due, source, ship in TEMPLATE_QA_STATES:
        ns = NexusState(
            state=code,
            has_nexus=True,
            established_on=None,
            filing_frequency=freq,
            api_enabled=False,
            is_collecting=True,
            shipping_taxable=ship,
            tax_source=source,
            next_filing_due=due,
            autofile_enrolled=False,
        )
        db.add(ns)
        states[code] = ns
    db.flush()

    # AutoFile is disabled in this clone: no state is enrolled or pending
    # enrollment, so no AutofileEnrollment rows are seeded. Every nexus state
    # therefore surfaces as "Not Enrolled in AutoFile" and the dashboard's
    # "AutoFile states" box stays hidden.

    # Economic nexus: evaluate each collecting state's CSV gross vs threshold.
    agg = load_aggregation()
    evaluated = datetime.utcnow() - timedelta(hours=5)
    for code, threshold in ENUS_THRESHOLD.items():
        gross = agg.by_state.get(code)
        sales = gross.gross if gross else Decimal("0")
        if sales >= threshold:
            status = EconomicNexusStatus.met
        elif sales >= threshold * APPROACHING_FLOOR:
            status = EconomicNexusStatus.approaching
        else:
            continue  # well below threshold -> not shown
        db.add(
            EconomicNexusResult(
                state=code,
                status=status,
                sales_amount=sales.quantize(Decimal("0.01")),
                transaction_count=0,
                threshold_amount=threshold,
                threshold_count=None,
                evaluated_at=evaluated,
            )
        )

    db.flush()
    print(
        f"    ✓ Dashboard config seeded ({len(states)} nexus states, "
        "AutoFile, economic nexus)"
    )
