"""Detailed Sales Tax Analysis — cross-state gross-sales report.

Backs the page reached from "View Gross Sales from All States" on a state's
Sales Tax Report. Every figure is derived at request time from the seeded CSV
transactions over the chosen date range; nothing is hardcoded.
"""

from __future__ import annotations

import calendar
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, Optional

from fastapi import APIRouter, Query
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.nexus import NexusState
from app.schemas.reports import (
    DetailedAnalysisResponse,
    NexusRow,
    NoNexusRow,
    ReportTotals,
)
from app.services.us_states import state_name
from scripts.seeds.csv_data import RangeBucket, aggregate_range

router = APIRouter(prefix="/reports", tags=["reports"])

CENTS = Decimal("0.01")
# Per-state statutory combined rate for the Expected columns (mirrors seed_summary).
STANDARD_RATE = {
    "WA": Decimal("0.089"), "CA": Decimal("0.086"), "NY": Decimal("0.085"),
    "TX": Decimal("0.0825"), "CO": Decimal("0.077"), "FL": Decimal("0.070"),
}
DEFAULT_RATE = Decimal("0.07")


def _q(value: Decimal) -> float:
    return float(value.quantize(CENTS, rounding=ROUND_HALF_UP))


def _default_range(today: date) -> tuple[date, date]:
    """First day of January (current year) → last day of the current month —
    the reference's default span for this report (e.g. Jan 1 – Jul 31, 2026)."""
    last = calendar.monthrange(today.year, today.month)[1]
    return date(today.year, 1, 1), date(today.year, today.month, last)


@router.get("/detailed_analysis", response_model=DetailedAnalysisResponse)
def detailed_analysis(
    start: Optional[date] = Query(None, description="Range start (YYYY-MM-DD)."),
    end: Optional[date] = Query(None, description="Range end (YYYY-MM-DD)."),
    db: Session = DbSession,
) -> DetailedAnalysisResponse:
    # FastAPI parses/validates the date params — malformed values 422 automatically.
    d_start, d_end = _default_range(datetime.utcnow().date())
    start_date = start or d_start
    end_date = end or d_end

    states = {ns.state: ns for ns in db.query(NexusState).all()}
    nexus_dates = {
        code: ns.established_on for code, ns in states.items() if ns.established_on
    }

    # start > end (or no matching transactions) → empty, like the reference.
    agg: dict[str, RangeBucket] = (
        {} if start_date > end_date else aggregate_range(start_date, end_date, nexus_dates)
    )

    with_nexus: list[NexusRow] = []
    without_nexus: list[NoNexusRow] = []
    # Accumulate totals in Decimal so aggregates never drift on float addition.
    t_total = t_taxed = t_collected = t_exp_taxable = t_exp_due = Decimal("0")
    for code, bucket in agg.items():
        ns = states.get(code)
        name = state_name(code) or code
        t_total += bucket.total_sales
        t_taxed += bucket.actual_taxed
        t_collected += bucket.actual_tax
        if ns is not None and ns.has_nexus:
            # Shipping only enters the expected base for states that tax it.
            expected_taxable = bucket.expected_item + (
                bucket.expected_shipping if ns.shipping_taxable else Decimal("0")
            )
            rate = STANDARD_RATE.get(code, DEFAULT_RATE)
            expected_due = expected_taxable * rate
            actual_collected = bucket.actual_tax
            difference = actual_collected - expected_due
            over_under: Literal["over", "under", "none"] = (
                "over" if difference > CENTS else "under" if difference < -CENTS else "none"
            )
            t_exp_taxable += expected_taxable
            t_exp_due += expected_due
            with_nexus.append(
                NexusRow(
                    state_code=code,
                    state_name=name,
                    nexus_established=ns.established_on.isoformat() if ns.established_on else None,
                    # Most US states are destination-sourced; fall back to that when a
                    # state hasn't set an explicit source, so every row shows a glyph.
                    tax_source=ns.tax_source.value if ns.tax_source else "destination",
                    shipping_taxable=ns.shipping_taxable,
                    total_sales=_q(bucket.total_sales),
                    item_subtotal=_q(bucket.item_subtotal),
                    shipping_handling=_q(bucket.shipping_handling),
                    actual_taxed=_q(bucket.actual_taxed),
                    actual_collected=_q(actual_collected),
                    expected_taxable=_q(expected_taxable),
                    expected_due=_q(expected_due),
                    difference=_q(difference),
                    over_under=over_under,
                    remit="actual" if actual_collected >= expected_due else "expected",
                )
            )
        else:
            # Real US states default to destination sourcing (matching the
            # reference's bag glyph); non-US "International" gets no glyph.
            without_nexus.append(
                NoNexusRow(
                    state_code=code,
                    state_name=name,
                    tax_source=(
                        ns.tax_source.value
                        if ns is not None and ns.tax_source
                        else ("destination" if state_name(code) is not None else None)
                    ),
                    shipping_taxable=ns.shipping_taxable if ns is not None else False,
                    total_sales=_q(bucket.total_sales),
                    item_subtotal=_q(bucket.item_subtotal),
                    shipping_handling=_q(bucket.shipping_handling),
                    actual_taxed=_q(bucket.actual_taxed),
                    actual_collected=_q(bucket.actual_tax),
                )
            )

    with_nexus.sort(key=lambda r: r.state_name)
    without_nexus.sort(key=lambda r: r.state_name)

    totals = ReportTotals(
        total_sales=_q(t_total),
        actual_taxed=_q(t_taxed),
        actual_collected=_q(t_collected),
        expected_taxable=_q(t_exp_taxable),
        expected_due=_q(t_exp_due),
    )

    return DetailedAnalysisResponse(
        start=start_date.isoformat(),
        end=end_date.isoformat(),
        has_data=bool(with_nexus or without_nexus),
        states_with_nexus=with_nexus,
        states_without_nexus=without_nexus,
        totals=totals,
    )
