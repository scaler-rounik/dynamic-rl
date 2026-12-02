"""Per-state summary (Sales Tax Report) endpoint backing /summary/{state}."""

from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.enums import FilingFrequency, TaxSource
from app.models.nexus import (
    Filing,
    NexusAddress,
    NexusState,
    PayPeriod,
    StateSummary,
)
from app.schemas.summary import (
    DeductionBreakdownItem,
    InsightsSchema,
    JurisdictionRow,
    PeriodSchema,
    SummaryResponse,
    SummaryTableSchema,
    VarianceBucket,
)
from app.services.filing_periods import period_covers
from app.services.transaction_variance import variance_for_period
from app.services.summary_templates import RecipeCtx, normalize_highlight, resolve
from app.services.us_states import state_name

router = APIRouter(prefix="/summary", tags=["summary"])

MONTHS = list(calendar.month_name)  # ["", "January", ...]


def _shift_period(period: str, delta: int) -> str:
    year, month = int(period[:4]), int(period[5:7])
    idx = (year * 12 + (month - 1)) + delta
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


def _period_stride(frequency: Optional[FilingFrequency]) -> int:
    """Number of months one prev/next step covers — so the arrows move by a
    whole filing period (a quarter/half-year/year), not a single month, and the
    label steps First Half 2026 → Second Half 2025, NY Q2 → NY Q1, etc."""
    if frequency == FilingFrequency.bimonthly:
        return 2
    if frequency in (FilingFrequency.quarterly, FilingFrequency.quarterly_prepay):
        return 3
    if frequency == FilingFrequency.semi_annual:
        return 6
    if frequency in (FilingFrequency.annually, FilingFrequency.fiscal_annual):
        return 12
    return 1


def _period_anchor(period: str, frequency: Optional[FilingFrequency]) -> str:
    """Normalize a YYYY-MM to its filing-period START month, so the label,
    navigation and Record-a-filing link all reference the same span. Monthly
    filers anchor to themselves; a quarter/half/year snaps to its first month."""
    stride = _period_stride(frequency)
    if stride == 1:
        return period
    year, month = int(period[:4]), int(period[5:7])
    start_month = ((month - 1) // stride) * stride + 1
    return f"{year:04d}-{start_month:02d}"


def _period_schema(
    period: str,
    frequency: Optional[FilingFrequency] = None,
    state: str = "",
) -> PeriodSchema:
    """Period header labels. Quarterly/semi-annual/annual filers get the
    reference's compact labels ("NY Q2 2026", "First Half 2026", "Year 2026")
    with the matching span, and prev/next step by a whole filing period so the
    Record-a-filing / overdue link always carries this period's start month.
    """
    year, month = int(period[:4]), int(period[5:7])
    last = calendar.monthrange(year, month)[1]
    abbr = calendar.month_abbr[month]
    month_label = f"{MONTHS[month]} {year}"
    range_label = f"{abbr} 1 - {abbr} {last}"
    if frequency in (FilingFrequency.quarterly, FilingFrequency.quarterly_prepay):
        q = (month - 1) // 3 + 1
        end_month = q * 3
        end_last = calendar.monthrange(year, end_month)[1]
        start_month = end_month - 2
        month_label = f"{state} Q{q} {year}"
        range_label = (
            f"{calendar.month_abbr[start_month]} 1 - "
            f"{calendar.month_abbr[end_month]} {end_last}"
        )
    elif frequency == FilingFrequency.semi_annual:
        first_half = month <= 6
        month_label = f"{'First' if first_half else 'Second'} Half {year}"
        range_label = "Jan 1 - Jun 30" if first_half else "Jul 1 - Dec 31"
    elif frequency == FilingFrequency.bimonthly:
        end_month = month + 1
        end_last = calendar.monthrange(year, end_month)[1]
        range_label = (
            f"{calendar.month_abbr[month]} 1 - "
            f"{calendar.month_abbr[end_month]} {end_last}"
        )
    elif frequency in (FilingFrequency.annually, FilingFrequency.fiscal_annual):
        month_label = f"Year {year}"
        range_label = "Jan 1 - Dec 31"
    stride = _period_stride(frequency)
    return PeriodSchema(
        period=period,
        month_label=month_label,
        range_label=range_label,
        prev_period=_shift_period(period, -stride),
        next_period=_shift_period(period, stride),
    )


def _filing_due(period: str, ns: NexusState) -> date:
    """Filing deadline for the VIEWED period, using the state's seeded schedule.

    The return is due on the state's own day-of-month (e.g. FL 17th, TX/CO 20th,
    WA 27th) in the month right after the filing period ends — so it is computed
    per period for every frequency. This makes the summary's "overdue" test vary
    as the user navigates: the current period isn't overdue yet, but stepping the
    arrow back to an already-elapsed period is. Falls back to the 25th when the
    state has no stored deadline day.
    """
    day = ns.next_filing_due.day if ns.next_filing_due else 25
    # Month after the period ends: anchor (period start) + stride lands on the
    # first month past the period, which is the filing month for that period.
    anchor = _period_anchor(period, ns.filing_frequency)
    stride = _period_stride(ns.filing_frequency)
    nxt = _shift_period(anchor, stride)
    year, month = int(nxt[:4]), int(nxt[5:7])
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(day, last))


def _table(
    summary: Optional[StateSummary],
    is_expected: bool,
    due_date: Optional[date] = None,
) -> SummaryTableSchema:
    if summary is None:
        return SummaryTableSchema(
            gross_sales=0,
            marketplace_sales=0,
            deductions_exemptions=0,
            state_taxable_sales=0,
            state_tax=0,
            local_taxable_sales=0,
            local_tax=0,
            jurisdictions=[],
            total_tax=0,
            payments_made=0,
            due_amount=0,
            due_date=due_date,
            excess_tax_collected=0.0 if is_expected else None,
        )
    rows = sorted(summary.jurisdictions, key=lambda j: j.jurisdiction_code)
    jurisdictions = [
        JurisdictionRow(
            code=j.jurisdiction_code,
            name=j.jurisdiction_name,
            rate=float(j.tax_rate),
            total_sales=float(j.total_sales),
            deductions=float(j.deductions),
            taxable_sales=float(j.taxable_sales),
            tax_amount=float(j.tax_amount),
        )
        for j in rows
    ]
    # Local tax = sum of jurisdiction rows; state tax = total minus local.
    local_tax = float(sum((Decimal(str(j.tax_amount)) for j in rows), Decimal("0")))
    total_tax = float(summary.state_local_total)
    state_tax = round(total_tax - local_tax, 2)
    state_taxable = float(summary.sales_subject_to_state_tax)
    # Local tax applies to the same taxable base as state tax; fall back to it.
    local_taxable = float(summary.sales_subject_to_local_tax) or state_taxable
    breakdown = [
        DeductionBreakdownItem(label=str(item["label"]), amount=float(item["amount"]))
        for item in (summary.deductions_breakdown or [])
    ]
    return SummaryTableSchema(
        gross_sales=float(summary.gross_sales),
        marketplace_sales=float(summary.marketplace_sales),
        deductions_exemptions=float(summary.deductions_exemptions),
        deductions_breakdown=breakdown,
        state_taxable_sales=state_taxable,
        state_tax=state_tax,
        local_taxable_sales=local_taxable,
        local_tax=local_tax,
        jurisdictions=jurisdictions,
        total_tax=total_tax,
        payments_made=float(summary.payments_made),
        due_amount=float(
            summary.min_or_expected_due
            if summary.min_or_expected_due is not None
            else summary.state_local_total
        ),
        due_date=due_date,
        excess_tax_collected=(float(summary.timely_filing_discount) if is_expected else None),
    )


def _default_period() -> str:
    """Open the Sales Tax Report on the CURRENT calendar month by default. A month
    with no seeded data still renders correctly ($0.00 rows), matching the
    reference, so the current month is always used regardless of available data."""
    from datetime import datetime

    today = datetime.utcnow().date()
    return f"{today.year:04d}-{today.month:02d}"


def _recorded_payments(db: Session, state: str, period: str) -> float:
    """Sum ``tax_amount_paid`` of recorded filings covering this month.

    Mirrors app.taxjar.com: the report's "Sales tax payments made" row reflects
    filings recorded on the Filing-History page, matched to the viewed month via
    each filing's pay-period window. Multiple filings for the same period append.
    """
    rows = (
        db.query(Filing.tax_amount_paid, PayPeriod.name)
        .join(PayPeriod, Filing.pay_period_id == PayPeriod.id)
        .filter(Filing.state == state)
        .all()
    )
    total = sum(
        (Decimal(str(amount)) for amount, name in rows if period_covers(name, period)),
        Decimal("0"),
    )
    return round(float(total), 2)


@router.get("/{state}", response_model=SummaryResponse)
def get_summary(
    state: str,
    period: Optional[str] = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    db: Session = DbSession,
) -> SummaryResponse:
    """Sales Tax Report for one state and filing period (Actual/Expected/Insights)."""
    code = state.upper()
    ns = db.query(NexusState).filter(NexusState.state == code).first()
    if ns is None:
        raise HTTPException(status_code=404, detail="State not found.")

    resolved = period or _default_period()

    def _load(view: str) -> Optional[StateSummary]:
        return (
            db.query(StateSummary)
            .filter(
                StateSummary.state == code,
                StateSummary.period == resolved,
                StateSummary.view == view,
            )
            .first()
        )

    actual_row = _load("actual")
    expected_row = _load("expected")
    due = _filing_due(resolved, ns)
    actual = _table(actual_row, is_expected=False, due_date=due)
    expected = _table(expected_row, is_expected=True, due_date=due)

    # Recorded filings (Filing History) override the seeded "payments made" so a
    # filing recorded for this month appears here and reduces the amount due.
    # Always reflect Filing History: assign `recorded` even when it's $0 so a
    # month with no recorded filing shows $0 paid (not a stale seeded value).
    recorded = _recorded_payments(db, code, resolved)
    actual.payments_made = recorded
    actual.due_amount = max(0.0, round(actual.total_tax - recorded, 2))
    expected.payments_made = recorded
    expected.due_amount = max(0.0, round(expected.total_tax - recorded, 2))
    # Excess tax = actual collected over the expected liability (if positive).
    excess = max(0.0, round(actual.total_tax - expected.total_tax, 2))
    expected.excess_tax_collected = excess

    # Attach the per-state template descriptor to each tab (GENERIC fallback).
    recipe = resolve(code)
    name = state_name(code)
    has_addr = (
        db.query(NexusAddress.id)
        .join(NexusState, NexusAddress.nexus_state_id == NexusState.id)
        .filter(NexusState.state == code)
        .first()
        is not None
    )
    actual.template = recipe(
        RecipeCtx(state=code, state_name=name, view="actual", table=actual,
                  summary=actual_row, section_rows=list(actual_row.section_rows) if actual_row else [],
                  due_date=due, excess_tax=0.0, has_nexus_address=has_addr)
    )
    expected.template = recipe(
        RecipeCtx(state=code, state_name=name, view="expected", table=expected,
                  summary=expected_row,
                  section_rows=list(expected_row.section_rows) if expected_row else [],
                  due_date=due, excess_tax=excess, has_nexus_address=has_addr)
    )
    # Derive each column's expected-tab highlight flag from its semantic role
    # (single source of truth; frontend reads col.highlight, not key strings).
    normalize_highlight(actual.template)
    normalize_highlight(expected.template)

    # Transaction insights: computed from the REAL per-transaction variances for
    # this state+period (same source the "View transactions" drill-down filters),
    # so each card's count exactly equals the number of rows the drill-down shows.
    p_year, p_month = int(resolved[:4]), int(resolved[5:7])
    p_start = date(p_year, p_month, 1)
    p_end = date(p_year, p_month, calendar.monthrange(p_year, p_month)[1])
    v = variance_for_period(db, code, p_start, p_end)
    over_amt = round(float(v.over_amount), 2)
    under_amt = round(float(v.under_amount), 2)  # negative or 0
    variance_ct = v.over_count + v.under_count
    net = round(over_amt + under_amt, 2)  # signed net
    insights = InsightsSchema(
        total_transactions=v.total,
        variance_count=variance_ct,
        variance_pct=round(variance_ct / v.total * 100, 1) if v.total else 0.0,
        net_variance=abs(net),
        over=VarianceBucket(
            count=v.over_count, amount=over_amt, plus_tip=v.over_count
        ),
        under=VarianceBucket(
            count=v.under_count,
            amount=under_amt,
            plus_tip=v.under_count,
            # "No sales tax charged" variant when the shortfall is because no tax
            # was collected at all (actual tax = 0 but expected tax is due).
            no_tax_charged=v.under_count > 0 and actual.total_tax == 0,
        ),
    )

    return SummaryResponse(
        state_code=code,
        state_name=state_name(code),
        filing_frequency=ns.filing_frequency.value if ns.filing_frequency else None,
        tax_source="origin" if ns.tax_source == TaxSource.origin else "destination",
        shipping_taxable=ns.shipping_taxable,
        period=_period_schema(
            _period_anchor(resolved, ns.filing_frequency), ns.filing_frequency, code
        ),
        gross_sales=actual.gross_sales,
        actual=actual,
        expected=expected,
        insights=insights,
    )
