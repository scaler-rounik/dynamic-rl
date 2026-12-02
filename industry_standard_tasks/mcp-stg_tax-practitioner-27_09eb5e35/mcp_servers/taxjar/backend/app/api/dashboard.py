"""Dashboard + economic-nexus insights endpoints."""

from __future__ import annotations

import calendar
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.enums import AutofileEnrollmentStatus, EconomicNexusStatus
from app.models.nexus import (
    AutofileEnrollment,
    EconomicNexusResult,
    NexusState,
    PayPeriod,
    StateSummary,
)
from app.schemas.dashboard import (
    AutofileNoticeSchema,
    AutofileStateSchema,
    CollectingStateSchema,
    DashboardResponse,
    EconomicNexusResponse,
    EconomicNexusStateSchema,
    ExpectedStateSchema,
    SummarySchema,
    TodoItemSchema,
    TodosSchema,
)
from app.services.us_states import DISTRICT_BY_CODE, state_name

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
nexus_router = APIRouter(prefix="/economic_nexus", tags=["economic-nexus"])

MONEY_EPSILON = Decimal("0.005")
# A tile shows "collection seems off" (amber) when actual collected differs from
# expected by more than this share OF THE ACTUAL collected — in EITHER direction
# (over- or under-collection). Verified against app.taxjar.com: tiles flip to amber
# at a ±10%-of-actual band (a tile 9.6% off reads "looks good", one 14% off reads
# "seems off"); direction does not matter.
COLLECTION_TOLERANCE = Decimal("0.10")


def _collection_off(actual: Decimal, expected: Optional[Decimal]) -> bool:
    """True when actual collection differs from expected by >10% of actual."""
    if expected is None:
        return False
    if abs(actual) <= MONEY_EPSILON:
        # Collected ~nothing: "off" only when something was actually owed.
        return abs(expected) > MONEY_EPSILON
    return abs(actual - expected) / abs(actual) > COLLECTION_TOLERANCE


def _previous_month(today: date) -> tuple[int, int]:
    """Return (year, month) of the calendar month before ``today``."""
    if today.month == 1:
        return today.year - 1, 12
    return today.year, today.month - 1


def _tile_period(today: date) -> str:
    """Open filing period shown on state tiles (previous calendar month)."""
    year, month = _previous_month(today)
    return f"{year:04d}-{month:02d}"


def _month_label(year: int, month: int) -> str:
    return f"{calendar.month_name[month]} {year}"


def _sum_for(
    db: Session, state: str, view: str, period: str
) -> Optional[Decimal]:
    """Sum of state_local_total for one state/view/period; None if no rows."""
    total = (
        db.query(func.sum(StateSummary.state_local_total))
        .filter(
            StateSummary.state == state,
            StateSummary.view == view,
            StateSummary.period == period,
        )
        .scalar()
    )
    return None if total is None else Decimal(str(total))


def _gross_for(db: Session, state: str, period: str) -> Decimal:
    """Gross sales for a state's actual-view summary in a period."""
    total = (
        db.query(func.sum(StateSummary.gross_sales))
        .filter(
            StateSummary.state == state,
            StateSummary.view == "actual",
            StateSummary.period == period,
        )
        .scalar()
    )
    return Decimal("0") if total is None else Decimal(str(total))


def _build_autofile_notice(today: date) -> AutofileNoticeSchema:
    prev_year, prev_month = _previous_month(today)
    last_day = calendar.monthrange(today.year, today.month)[1]
    return AutofileNoticeSchema(
        skipped_period=_month_label(prev_year, prev_month),
        processing_period=_month_label(today.year, today.month),
        processing_after=date(today.year, today.month, last_day),
    )


def _build_todos(db: Session, today: date) -> TodosSchema:
    """Derive the dashboard to-do list from the data.

    * **Register** — every state where economic nexus is ``met`` but the
      business isn't registered there yet (no nexus state with a state tax
      id on file).
    * **File** — for each registered nexus state, the most recent filing
      period whose due date is on/before ``today`` (the frozen app date) but
      has no closed filing recorded (``PayPeriod.completed`` is False).
    """
    items: list[TodoItemSchema] = []
    nexus_by_state = {
        ns.state: ns
        for ns in db.query(NexusState).filter(NexusState.has_nexus.is_(True)).all()
    }

    met = (
        db.query(EconomicNexusResult)
        .filter(EconomicNexusResult.status == EconomicNexusStatus.met)
        .order_by(EconomicNexusResult.state)
        .all()
    )
    for row in met:
        ns = nexus_by_state.get(row.state)
        if ns is not None and (ns.state_tax_id or "").strip():
            continue  # already registered
        name = state_name(row.state)
        items.append(
            TodoItemSchema(
                kind="register",
                state_code=row.state,
                state_name=name,
                title=f"Register in {name}",
                href=(
                    f"/account/state_settings/{row.state}"
                    if ns is not None
                    else "/economic_nexus"
                ),
            )
        )

    for code in sorted(nexus_by_state):
        ns = nexus_by_state[code]
        if not (ns.state_tax_id or "").strip():
            continue  # unregistered states get the "Register" to-do instead
        district_id = DISTRICT_BY_CODE.get(code)
        if district_id is None:
            continue
        latest_due = (
            db.query(PayPeriod)
            .filter(
                PayPeriod.district_id == district_id,
                PayPeriod.due_by.isnot(None),
                PayPeriod.due_by <= today,
            )
            .order_by(PayPeriod.due_by.desc(), PayPeriod.sort_order)
            .first()
        )
        if latest_due is None or latest_due.completed:
            continue
        name = state_name(code)
        items.append(
            TodoItemSchema(
                kind="file",
                state_code=code,
                state_name=name,
                title=f"File {latest_due.name} return for {name}",
                href=f"/payments/new?state={code}",
                due_by=latest_due.due_by,
            )
        )

    return TodosSchema(count=len(items), items=items)


@router.get("", response_model=DashboardResponse)
def get_dashboard(db: Session = DbSession) -> DashboardResponse:
    """Aggregate everything the sales-tax insights dashboard renders."""
    today = datetime.utcnow().date()
    period = _tile_period(today)

    pending_enrollments = (
        db.query(NexusState)
        .join(AutofileEnrollment, AutofileEnrollment.nexus_state_id == NexusState.id)
        .filter(AutofileEnrollment.status == AutofileEnrollmentStatus.pending)
        .order_by(NexusState.id)
        .all()
    )
    autofile_states = [
        AutofileStateSchema(
            state_code=ns.state,
            state_name=state_name(ns.state),
            enrollment_status="pending",
        )
        for ns in pending_enrollments
    ]

    collecting = (
        db.query(NexusState)
        .filter(NexusState.is_collecting.is_(True))
        .order_by(NexusState.next_filing_due, NexusState.id)
        .all()
    )
    collecting_states: list[CollectingStateSchema] = []
    for ns in collecting:
        actual = _sum_for(db, ns.state, "actual", period) or Decimal("0")
        expected = _sum_for(db, ns.state, "expected", period)
        warning = _collection_off(actual, expected)
        collecting_states.append(
            CollectingStateSchema(
                state_code=ns.state,
                state_name=state_name(ns.state),
                next_filing_due=ns.next_filing_due,
                filing_frequency=(
                    ns.filing_frequency.value if ns.filing_frequency else None
                ),
                actual_collected=float(actual),
                warning=warning,
                gross_sales=float(_gross_for(db, ns.state, period)),
                # Popover's "expected" line: fall back to actual when no expected row.
                expected_due=float(expected if expected is not None else actual),
            )
        )

    expected_nexus = (
        db.query(NexusState)
        .filter(NexusState.has_nexus.is_(True), NexusState.is_collecting.is_(False))
        .order_by(NexusState.next_filing_due, NexusState.id)
        .all()
    )
    expected_states = [
        ExpectedStateSchema(
            state_code=ns.state,
            state_name=state_name(ns.state),
            next_filing_due=ns.next_filing_due,
            filing_frequency=(
                ns.filing_frequency.value if ns.filing_frequency else None
            ),
            expected_due=float(
                _sum_for(db, ns.state, "expected", period) or Decimal("0")
            ),
            gross_sales=float(_gross_for(db, ns.state, period)),
            actual_collected=float(_sum_for(db, ns.state, "actual", period) or Decimal("0")),
        )
        for ns in expected_nexus
        if not any(af.state_code == ns.state for af in autofile_states)
    ]

    year_prefix = f"{today.year:04d}-%"
    totals = (
        db.query(
            func.sum(StateSummary.gross_sales),
            func.sum(StateSummary.sales_subject_to_state_tax),
            func.sum(StateSummary.state_local_total),
        )
        .filter(StateSummary.view == "actual", StateSummary.period.like(year_prefix))
        .one()
    )
    summary = SummarySchema(
        year=today.year,
        gross_sales=float(totals[0] or 0),
        taxed_sales=float(totals[1] or 0),
        sales_tax_collected=float(totals[2] or 0),
    )

    return DashboardResponse(
        autofile_notice=_build_autofile_notice(today) if autofile_states else None,
        autofile_states=autofile_states,
        collecting_states=collecting_states,
        expected_states=expected_states,
        summary=summary,
        todos=_build_todos(db, today),
    )


def _nexus_schema(row: EconomicNexusResult, today: date) -> EconomicNexusStateSchema:
    quarter = (today.month - 1) // 3 + 1
    met = row.status == EconomicNexusStatus.met
    description = (
        "The economic nexus requirements for sales were met."
        if met
        else "You met 75% of the economic nexus requirements for sales."
    )
    return EconomicNexusStateSchema(
        state_code=row.state,
        state_name=state_name(row.state),
        status="met" if met else "approaching",
        description=description,
        sales_amount=float(row.sales_amount),
        threshold_amount=float(row.threshold_amount),
        transaction_count=row.transaction_count,
        threshold_count=row.threshold_count,
        lookback_label="Previous 12 months",
        current_period_label=f"Q{quarter} {today.year - 1} - Q{quarter} {today.year}",
    )


@nexus_router.get("", response_model=EconomicNexusResponse)
def get_economic_nexus(db: Session = DbSession) -> EconomicNexusResponse:
    """States that met or are approaching economic nexus thresholds."""
    today = datetime.utcnow().date()
    rows = (
        db.query(EconomicNexusResult)
        .filter(EconomicNexusResult.status != EconomicNexusStatus.not_met)
        .order_by(EconomicNexusResult.id)
        .all()
    )
    last_updated = max(
        (row.evaluated_at for row in rows), default=datetime.utcnow()
    )
    return EconomicNexusResponse(
        last_updated_at=last_updated,
        states_met=[
            _nexus_schema(r, today)
            for r in rows
            if r.status == EconomicNexusStatus.met
        ],
        states_approaching=[
            _nexus_schema(r, today)
            for r in rows
            if r.status == EconomicNexusStatus.approaching
        ],
    )
