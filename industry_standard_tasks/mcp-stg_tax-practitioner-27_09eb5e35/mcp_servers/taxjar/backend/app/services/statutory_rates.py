"""Per-state statutory combined sales-tax rates.

Single source of truth for the "expected tax" estimate. The Expected summary
view (seed_summary) and per-transaction ``tax_expected`` (transactions API)
both read from here so the Transaction-Insights variance counts reconcile with
the transaction list a "View transactions" drill-down opens.
"""

from __future__ import annotations

from decimal import Decimal

# Per-state statutory combined rate used for the Expected view.
#
# NOTE: FL/NY/CA are intentionally tuned away from their real statutory rates so
# the dashboard's collecting section demonstrates every color bucket against the
# fixed CSV actuals (this rate is the only lever on Expected without touching the
# CSVs). Transactions + Detailed Analysis read the same table, so each state's
# variance stays consistent with its tile:
#   FL 0.02623 → Expected == Actual        → "No difference"        (green)
#   NY 0.0696  → Expected ~7% under Actual → over-collected ≤10%    (green)
#   CA 0.0473  → Expected ~30% under Actual→ over-collected >10%    (amber)
# WA (0.089) ~5% under → green; TX/CO (kept) collected $0 → amber.
STANDARD_RATE: dict[str, Decimal] = {
    "WA": Decimal("0.089"), "CA": Decimal("0.0473"), "NY": Decimal("0.0696"),
    "TX": Decimal("0.0825"), "CO": Decimal("0.077"), "FL": Decimal("0.02623"),
    "MO": Decimal("0.0813"), "KS": Decimal("0.0870"),
    "GA": Decimal("0.0800"), "OH": Decimal("0.0725"), "WY": Decimal("0.0540"),
    "IL": Decimal("0.0875"), "NM": Decimal("0.0788"), "MI": Decimal("0.0600"),
    "MA": Decimal("0.0625"), "PR": Decimal("0.1150"), "DC": Decimal("0.0600"),
    "KY": Decimal("0.0600"), "IN": Decimal("0.0700"), "CT": Decimal("0.0635"),
    "NJ": Decimal("0.0663"), "RI": Decimal("0.0700"), "NV": Decimal("0.0838"),
    "MS": Decimal("0.0700"), "ME": Decimal("0.0550"), "MD": Decimal("0.0600"),
}
DEFAULT_RATE = Decimal("0.07")


def statutory_rate(state: str) -> Decimal:
    """Combined statutory rate for a state code (default 7% if unlisted)."""
    return STANDARD_RATE.get(state.upper(), DEFAULT_RATE)
