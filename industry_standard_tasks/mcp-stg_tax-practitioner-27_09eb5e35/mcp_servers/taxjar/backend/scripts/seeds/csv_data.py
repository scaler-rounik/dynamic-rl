"""Aggregate the 11 seeded CSV transaction files into per-state / per-period
figures. Single source of truth for all derived $ values (dashboard tiles,
YTD summary, tooltip, summary report, economic nexus).

Read-only over backend/data/csv_imports/*.csv — never modifies them.
"""

from __future__ import annotations

import csv
import glob
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
CSV_DIR = BACKEND_ROOT / "data" / "csv_imports"

MARKETPLACE_EXEMPTION = "marketplace"
EXEMPT_TYPES = {"wholesale", "government", "other"}

# Display labels for the Deductions/Exemptions tooltip breakdown.
EXEMPT_LABELS = {
    "wholesale": "Wholesale or Resale Exempt",
    "government": "Government Entity Exempt",
    "other": "Entity Exempt",
}


def _dec(value: str | None, *, field: str = "amount") -> Decimal:
    """Parse a CSV money/quantity cell. Empty is a legitimate 0; a non-empty
    but unparseable value is a data error and must fail seeding atomically
    rather than silently corrupting every derived total."""
    text = (value or "").strip()
    if not text:
        return Decimal("0")
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Malformed numeric value for {field!r}: {value!r}") from exc


class Bucket:
    __slots__ = (
        "gross", "marketplace", "deductions", "taxable", "tax",
        "food_taxable", "food_tax", "dedux_by_cat", "shipping_total",
    )

    def __init__(self) -> None:
        self.gross = Decimal("0")
        self.marketplace = Decimal("0")
        self.deductions = Decimal("0")
        self.taxable = Decimal("0")
        self.tax = Decimal("0")
        # Food-code (40030) portion of the taxable base + its tax. Some states
        # (KS/MO/IL) break food sales into a separate jurisdiction row.
        self.food_taxable = Decimal("0")
        self.food_tax = Decimal("0")
        # Deductions/Exemptions split by exempt category (label -> $), for the
        # tooltip breakdown. Shipping is added by the seed per shipping_taxable.
        self.dedux_by_cat: dict[str, Decimal] = {}
        # Total non-marketplace shipping+handling (a deduction where shipping
        # isn't taxable — the seed decides whether to surface it).
        self.shipping_total = Decimal("0")


class Aggregation:
    """Aggregated CSV data keyed by state and (state, period)."""

    def __init__(self) -> None:
        # (state, period "YYYY-MM") -> Bucket
        self.by_state_period: dict[tuple[str, str], Bucket] = defaultdict(Bucket)
        # (state, period) -> {city -> Bucket}
        self.cities: dict[tuple[str, str], dict[str, Bucket]] = defaultdict(
            lambda: defaultdict(Bucket)
        )
        # state -> Bucket (all periods)
        self.by_state: dict[str, Bucket] = defaultdict(Bucket)

    def periods_for(self, state: str) -> list[str]:
        return sorted({p for (s, p) in self.by_state_period if s == state})

    def latest_period(self, state: str) -> str | None:
        periods = self.periods_for(state)
        return periods[-1] if periods else None


FOOD_TAX_CODE = "40030"


def _add(
    bucket: Bucket,
    line_gross: Decimal,
    tax: Decimal,
    exemption: str,
    tax_code: str = "",
    shipping: Decimal = Decimal("0"),
) -> None:
    bucket.gross += line_gross
    bucket.tax += tax
    if exemption == MARKETPLACE_EXEMPTION:
        bucket.marketplace += line_gross
    elif exemption in EXEMPT_TYPES:
        bucket.deductions += line_gross
        label = EXEMPT_LABELS.get(exemption, "Entity Exempt")
        bucket.dedux_by_cat[label] = bucket.dedux_by_cat.get(label, Decimal("0")) + line_gross
    else:
        bucket.taxable += line_gross
        if tax_code == FOOD_TAX_CODE:
            bucket.food_taxable += line_gross
            bucket.food_tax += tax
    # Track non-marketplace shipping; the seed turns it into a "Shipping"
    # deduction line for states where shipping isn't taxable.
    if shipping and exemption != MARKETPLACE_EXEMPTION:
        bucket.shipping_total += shipping


class RangeBucket:
    """Per-state aggregation over an arbitrary date range, backing the
    Detailed Sales Tax Analysis report."""

    __slots__ = (
        "total_sales", "actual_taxed", "actual_tax",
        "expected_item", "expected_shipping",
        "item_subtotal", "shipping_handling",
    )

    def __init__(self) -> None:
        self.total_sales = Decimal("0")      # all gross sales + shipping/handling (net of refunds)
        self.actual_taxed = Decimal("0")     # taxable (non-marketplace, non-exempt) sales
        self.actual_tax = Decimal("0")       # sales tax actually collected
        # Expected taxable base, split so the caller can include shipping only
        # for states where shipping is taxable (non-marketplace, on/after nexus).
        self.expected_item = Decimal("0")
        self.expected_shipping = Decimal("0")
        self.item_subtotal = Decimal("0")    # unit_price × qty (Total Sales Breakdown)
        self.shipping_handling = Decimal("0")  # shipping + handling (Total Sales Breakdown)


def aggregate_range(
    start: date,
    end: date,
    nexus_dates: dict[str, date] | None = None,
) -> dict[str, RangeBucket]:
    """Aggregate every transaction with a date in [start, end] per ship-to state.

    ``nexus_dates`` maps a state to the date nexus was established; a sale only
    counts toward ``expected_taxable`` if it happened on/after that date (states
    with no established date include everything). Marketplace-facilitated sales
    are excluded from ``expected_taxable`` since the marketplace remits them.
    """
    nexus_dates = nexus_dates or {}
    out: dict[str, RangeBucket] = defaultdict(RangeBucket)
    for path in sorted(glob.glob(str(CSV_DIR / "*.csv"))):
        lines = Path(path).read_text().splitlines()
        if len(lines) < 3:
            continue
        header = lines[1].split(",")
        for row in csv.DictReader(lines[2:], fieldnames=header):
            state = (row.get("to_state") or "").strip().upper()
            if not state:
                continue
            raw_date = (row.get("transaction_date") or "").strip()
            if not raw_date:
                continue  # genuinely blank date — nothing to attribute
            try:
                tx_date = date.fromisoformat(raw_date[:10])
            except ValueError as exc:
                raise ValueError(
                    f"Malformed transaction_date {raw_date!r} in {Path(path).name}"
                ) from exc
            if tx_date < start or tx_date > end:
                continue
            exemption = (row.get("exemption_type") or "").strip()
            item_subtotal = _dec(row.get("item_unit_price"), field="item_unit_price") * _dec(
                row.get("item_quantity"), field="item_quantity"
            )
            ship_handle = _dec(row.get("item_shipping"), field="item_shipping") + _dec(
                row.get("item_handling"), field="item_handling"
            )
            line_gross = item_subtotal + ship_handle
            tax = _dec(row.get("item_sales_tax"), field="item_sales_tax")
            bucket = out[state]
            bucket.total_sales += line_gross
            bucket.item_subtotal += item_subtotal
            bucket.shipping_handling += ship_handle
            bucket.actual_tax += tax
            is_marketplace = exemption == MARKETPLACE_EXEMPTION
            is_exempt = exemption in EXEMPT_TYPES
            # Actually-taxed = the taxable base (not marketplace, not exempt), net of refunds.
            if not is_marketplace and not is_exempt:
                bucket.actual_taxed += line_gross
            # Expected taxable = TaxJar's estimate: non-marketplace sales on/after the
            # nexus date, exemptions NOT considered (so exempt items are included).
            # Item vs shipping kept apart so shipping can be dropped for states that
            # don't tax it.
            nexus_on = nexus_dates.get(state)
            after_nexus = nexus_on is None or tx_date >= nexus_on
            if not is_marketplace and after_nexus:
                bucket.expected_item += item_subtotal
                bucket.expected_shipping += ship_handle
    return dict(out)


def load_aggregation() -> Aggregation:
    agg = Aggregation()
    for path in sorted(glob.glob(str(CSV_DIR / "*.csv"))):
        lines = Path(path).read_text().splitlines()
        if len(lines) < 3:
            continue
        header = lines[1].split(",")
        for row in csv.DictReader(lines[2:], fieldnames=header):
            state = (row.get("to_state") or "").strip().upper()
            if not state:
                continue
            period = (row.get("transaction_date") or "")[:7]
            if len(period) != 7:
                continue
            city = (row.get("to_city") or "").strip()
            exemption = (row.get("exemption_type") or "").strip()
            shipping = _dec(row.get("item_shipping"), field="item_shipping") + _dec(
                row.get("item_handling"), field="item_handling"
            )
            line_gross = (
                _dec(row.get("item_unit_price"), field="item_unit_price")
                * _dec(row.get("item_quantity"), field="item_quantity")
                + shipping
            )
            tax = _dec(row.get("item_sales_tax"), field="item_sales_tax")
            tax_code = (row.get("item_product_tax_code") or "").strip()
            _add(agg.by_state_period[(state, period)], line_gross, tax, exemption, tax_code, shipping)
            _add(agg.by_state[state], line_gross, tax, exemption, tax_code, shipping)
            if city:
                _add(agg.cities[(state, period)][city], line_gross, tax, exemption, tax_code, shipping)
    return agg
