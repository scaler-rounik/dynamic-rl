"""
Filing History (Payments) API
=============================

Backs the "Filing History" page (``/filing-history`` in this clone, ``/payments``
on app.taxjar.com). Lists recorded sales-tax filings, exposes the totals shown
in the page header, and supports the full record/edit/delete lifecycle plus the
dynamic pay-period + filing-instructions lookups used by the Record-a-filing
form.

Base URL: ``/api/payments``

Endpoints mirror the reference 1:1 (only the ``/api`` prefix is added):

* ``GET  /api/payments``                     — list filings + totals (filterable)
* ``POST /api/payments``                     — record a filing
* ``GET  /api/payments/{id}``                — fetch one filing (edit form)
* ``PATCH /api/payments/{id}``               — update a filing (409 if period locked)
* ``DELETE /api/payments/{id}``              — delete a filing (409 if period locked)
* ``GET  /api/payments/states``              — states available in the form
* ``GET  /api/payments/pay_periods``         — pay periods for a district
* ``GET  /api/payments/filing_instructions`` — "How to file" links for a district
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import asc
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.enums import FilingFrequency, FilingSource
from app.models.nexus import Filing, NexusState, PayPeriod
from app.services.pay_periods import (
    DEFAULT_DUE_RULE,
    MONTHLY_DUE_RULE,
    future_periods,
)
from app.services.us_states import (
    DISTRICT_BY_CODE,
    DISTRICT_BY_ID,
    STATE_NAMES,
    filing_instruction_links,
    state_name,
)

router = APIRouter(prefix="/payments", tags=["payments"])

# Furthest future month the pay-period list will generate on demand (guards the
# `through` query param, whose regex otherwise admits up to 9999-12 → ~95k rows).
MAX_FUTURE_MONTHS = 24


# =============================================================================
# Pydantic Schemas
# =============================================================================


class FilingEntry(BaseModel):
    """A single recorded filing row in the Filing History table."""

    id: int = Field(..., description="Unique identifier of the filing.", examples=[9436473])
    state: str = Field(..., description="Two-letter state code.", examples=["CA"])
    state_name: str = Field(..., description="Display name of the state.", examples=["California"])
    district_id: int = Field(..., description="TaxJar district id for the state.", examples=[5])
    pay_period_id: Optional[int] = Field(
        None, description="Id of the associated pay period, if any.", examples=[685]
    )
    tax_period: str = Field(
        ..., description="Display name of the filing period.", examples=["Fiscal Year 2025-2026"]
    )
    due_by: Optional[str] = Field(
        None, description="Period due date (YYYY-MM-DD).", examples=["2026-07-31"]
    )
    tax_amount_paid: float = Field(..., description="Amount paid to the state.", examples=[200.0])
    discount: float = Field(..., description="State discount applied.", examples=[20.0])
    filed_on: str = Field(..., description="Date the filing was recorded (YYYY-MM-DD).")
    description: Optional[str] = Field(None, description="Optional notes on the filing.")
    close_period: bool = Field(..., description="Whether the period was marked closed & paid.")
    return_copy_url: Optional[str] = Field(
        None, description="URL of the AutoFile return copy, if available."
    )
    period_closed: bool = Field(
        ..., description="Whether the period is closed (drives the green lock icon)."
    )
    source: str = Field(..., description="How the filing was created: manual or autofile.")

    class Config:
        from_attributes = True


class FilingListResponse(BaseModel):
    """Response for listing filings, including the header totals."""

    payments: List[FilingEntry] = Field(..., description="Filings matching the filters.")
    sales_tax_paid: float = Field(..., description="Sum of Tax Amount Paid across the results.")
    discounts: float = Field(..., description="Sum of Discount across the results.")
    total: int = Field(..., description="Number of filings matching the filters.")


class StateOption(BaseModel):
    """A state option for the form's State dropdown."""

    district_id: int = Field(..., examples=[5])
    code: str = Field(..., examples=["CA"])
    name: str = Field(..., examples=["California"])


class PayPeriodOption(BaseModel):
    """A pay-period option for the form's Filing period dropdown."""

    id: int = Field(..., examples=[685])
    name: str = Field(..., examples=["Fiscal Year 2025-2026"])
    due_by: Optional[str] = Field(
        None,
        description="Period due date (YYYY-MM-DD); null for fiscal/annual periods.",
        examples=["2026-07-31"],
    )
    completed: bool = Field(..., description="Whether the period shows '(Completed)'.")

    class Config:
        from_attributes = True


class FilingInstructions(BaseModel):
    """"How to file" sidebar content for a state."""

    state_name: str = Field(..., examples=["California"])
    online_url: Optional[str] = Field(None, description="File & pay online URL.")
    form_url: Optional[str] = Field(None, description="Physical form URL.")


class FilingWrite(BaseModel):
    """Request body for recording or updating a filing."""

    district_id: int = Field(..., description="TaxJar district id of the state.", examples=[5])
    pay_period_id: Optional[int] = Field(
        None, description="Id of the selected pay period.", examples=[685]
    )
    filed_on: str = Field(..., description="Date of filing (YYYY-MM-DD or MM/DD/YYYY).")
    amount: Decimal = Field(..., description="Amount paid.", ge=0, examples=[200.0])
    discount: Decimal = Field(Decimal("0"), description="State discount.", ge=0, examples=[20.0])
    description: Optional[str] = Field(None, description="Optional notes.")
    close_period: bool = Field(True, description="Mark the period closed & paid in full.")


# =============================================================================
# Helpers
# =============================================================================


def _parse_date(value: str, field: str) -> date:
    """Parse YYYY-MM-DD or MM/DD/YYYY, raising 400 on invalid input."""
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise HTTPException(
        status_code=400,
        detail=f"Invalid {field} date '{value}'. Use YYYY-MM-DD or MM/DD/YYYY.",
    )


def _district_code(district_id: int) -> str:
    """Resolve a district id to a state code, raising 400 if unknown."""
    entry = DISTRICT_BY_ID.get(district_id)
    if not entry:
        raise HTTPException(status_code=400, detail=f"Unknown state (district_id {district_id}).")
    return entry[0]


def _is_locked(filing: Filing) -> bool:
    """A filing whose period is closed (or was filed by AutoFile) is locked."""
    return bool(filing.close_period) or filing.source == FilingSource.autofile


LOCKED_DETAIL = "This filing period is closed and locked; the filing can't be edited or deleted."


def _ensure_unlocked(filing: Filing) -> None:
    """Reject mutations to a locked filing with 409 Conflict."""
    if _is_locked(filing):
        raise HTTPException(status_code=409, detail=LOCKED_DETAIL)


def _to_entry(filing: Filing) -> FilingEntry:
    return FilingEntry(
        id=filing.id,
        state=filing.state,
        state_name=state_name(filing.state),
        district_id=filing.district_id,
        pay_period_id=filing.pay_period_id,
        tax_period=filing.tax_period,
        due_by=filing.due_by.isoformat() if filing.due_by else None,
        tax_amount_paid=float(filing.tax_amount_paid),
        discount=float(filing.discount),
        filed_on=filing.filed_on.isoformat(),
        description=filing.description,
        close_period=filing.close_period,
        return_copy_url=filing.return_copy_url,
        # A closed period shows the green lock; AutoFile filings are always closed.
        period_closed=_is_locked(filing),
        source=filing.source.value,
    )


# =============================================================================
# Lookup endpoints (form support) — declared before /{id} so they never collide.
# =============================================================================


@router.get("/states", response_model=List[StateOption], summary="States for the filing form")
def list_states(db: Session = DbSession) -> List[StateOption]:
    """Only the states shown on the dashboard — those where the user has nexus
    (``has_nexus=True``). Filtering by the same flag the dashboard uses keeps the
    Record-a-filing dropdown in sync automatically as states are added/removed via
    "Add State with Nexus"."""
    nexus_states = (
        db.query(NexusState.state).filter(NexusState.has_nexus.is_(True)).all()
    )
    options: List[StateOption] = []
    for (code,) in nexus_states:
        district_id = DISTRICT_BY_CODE.get(code)
        if district_id is None:
            continue
        options.append(
            StateOption(district_id=district_id, code=code, name=state_name(code))
        )
    options.sort(key=lambda o: o.name)
    return options


@router.get(
    "/filter_states",
    response_model=List[StateOption],
    summary="States that have at least one filing (for the list-page filter)",
)
def list_filter_states(db: Session = DbSession) -> List[StateOption]:
    """Only states with a recorded filing, so the filter dropdown mirrors the table."""
    rows = db.query(Filing.district_id).distinct().all()
    options: List[StateOption] = []
    for (district_id,) in rows:
        entry = DISTRICT_BY_ID.get(district_id)
        if entry is None:
            continue
        code, _name = entry
        options.append(
            StateOption(district_id=district_id, code=code, name=STATE_NAMES.get(code, code))
        )
    options.sort(key=lambda o: o.name)
    return options


def _extend_future_periods(
    db: Session, district_id: int, code: str, through: str
) -> None:
    """Ensure a period covering ``through`` ("YYYY-MM") exists, creating the
    current in-progress period and any future ones on demand — for ANY frequency.

    The seeded periods are anchored to today and only list CLOSED periods going
    back, so both the in-progress period and any future month the user navigated
    to on the Sales Tax Report have no row. When "Record a filing" is opened for
    such a period we generate the gap so the dropdown can offer (and lock to) it —
    matching the reference, which offers e.g. "NY Q2 2026" while July is open.
    """
    ns = db.query(NexusState).filter(NexusState.state == code).first()
    # Default (unset) frequency is treated as monthly, mirroring the seeder.
    frequency = (ns.filing_frequency if ns else None) or FilingFrequency.monthly

    covered = {
        name for (name,) in db.query(PayPeriod.name).filter(
            PayPeriod.district_id == district_id
        )
    }
    due_day, weekend = MONTHLY_DUE_RULE.get(code, DEFAULT_DUE_RULE)
    generated = future_periods(
        frequency, code, through, date.today(), due_day=due_day, weekend=weekend
    )
    # Continue sort_order below the current minimum (most-negative) so a SECOND
    # extension keeps strict descending chronology. `future_periods` numbers
    # relative to today, which would collide with earlier future rows.
    next_sort_order = min(
        (so for (so,) in db.query(PayPeriod.sort_order).filter(
            PayPeriod.district_id == district_id
        )),
        default=0,
    )
    rows = []
    for gp in generated:
        if gp.name in covered:
            continue
        next_sort_order -= 1
        rows.append(
            {
                "district_id": district_id,
                "name": gp.name,
                "due_by": gp.due_by,
                "completed": False,
                "sort_order": next_sort_order,
            }
        )
    if rows:
        # Atomic against the uq_pay_period_district_name constraint: a concurrent
        # request that already inserted the same (district, name) is ignored here
        # rather than duplicating the row or failing at commit.
        db.execute(
            sqlite_insert(PayPeriod).on_conflict_do_nothing(
                index_elements=["district_id", "name"]
            ),
            rows,
        )
        db.commit()


@router.get(
    "/pay_periods",
    response_model=List[PayPeriodOption],
    summary="Pay periods for a district",
)
def list_pay_periods(
    district_id: int = Query(..., description="TaxJar district id of the state."),
    through: Optional[str] = Query(
        None,
        description="Extend the list forward to include this month ('YYYY-MM') if "
        "it's a future monthly period not yet seeded (from a Sales Tax Report).",
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
    ),
    db: Session = DbSession,
) -> List[PayPeriodOption]:
    """Filing periods offered for a state, most recent first."""
    if through is not None:
        # Bound the future horizon: the regex admits up to 9999-12, which would
        # generate ~95k monthly rows. Reject anything beyond MAX_FUTURE_MONTHS
        # past the current month before invoking the generator.
        today = date.today()
        ty, tm = int(through[:4]), int(through[5:7])
        horizon = (today.year * 12 + (today.month - 1)) + MAX_FUTURE_MONTHS
        if (ty * 12 + (tm - 1)) > horizon:
            raise HTTPException(
                status_code=422,
                detail=f"'through' is beyond the supported {MAX_FUTURE_MONTHS}-month horizon.",
            )
        entry = DISTRICT_BY_ID.get(district_id)
        if entry is not None:
            _extend_future_periods(db, district_id, entry[0], through)
    periods = (
        db.query(PayPeriod)
        .filter(PayPeriod.district_id == district_id)
        .order_by(asc(PayPeriod.sort_order))
        .all()
    )
    return [
        PayPeriodOption(
            id=p.id,
            name=p.name,
            due_by=p.due_by.isoformat() if p.due_by else None,
            completed=p.completed,
        )
        for p in periods
    ]


@router.get(
    "/filter_pay_periods",
    response_model=List[PayPeriodOption],
    summary="Pay periods that have at least one filing (for the list-page filter)",
)
def list_filter_pay_periods(
    district_id: Optional[int] = Query(
        None, description="Optional: only periods for this state (district id)."
    ),
    db: Session = DbSession,
) -> List[PayPeriodOption]:
    """Only pay periods with a recorded filing, so the filter mirrors the table."""
    filing_q = db.query(Filing.pay_period_id).filter(Filing.pay_period_id.isnot(None))
    if district_id is not None:
        filing_q = filing_q.filter(Filing.district_id == district_id)
    period_ids = [pid for (pid,) in filing_q.distinct().all()]
    if not period_ids:
        return []
    periods = (
        db.query(PayPeriod)
        .filter(PayPeriod.id.in_(period_ids))
        .order_by(asc(PayPeriod.sort_order))
        .all()
    )
    return [
        PayPeriodOption(
            id=p.id,
            name=p.name,
            due_by=p.due_by.isoformat() if p.due_by else None,
            completed=p.completed,
        )
        for p in periods
    ]


@router.get(
    "/filing_instructions",
    response_model=FilingInstructions,
    summary="'How to file' links for a district",
)
def get_filing_instructions(
    district_id: int = Query(..., description="TaxJar district id of the state."),
) -> FilingInstructions:
    code = _district_code(district_id)
    online_url, form_url = filing_instruction_links(code)
    return FilingInstructions(
        state_name=state_name(code), online_url=online_url, form_url=form_url
    )


# =============================================================================
# CRUD endpoints
# =============================================================================


@router.get("", response_model=FilingListResponse, summary="List filings")
@router.get("/", response_model=FilingListResponse, include_in_schema=False)
def list_filings(
    district_id: Optional[int] = Query(None, description="Filter by state (district id)."),
    pay_period_id: Optional[int] = Query(None, description="Filter by pay period id."),
    db: Session = DbSession,
) -> FilingListResponse:
    query = db.query(Filing)
    if district_id is not None:
        query = query.filter(Filing.district_id == district_id)
    if pay_period_id is not None:
        query = query.filter(Filing.pay_period_id == pay_period_id)

    # Most recent filing first (matches the reference ordering).
    rows = query.order_by(Filing.filed_on.desc(), Filing.id.desc()).all()

    entries = [_to_entry(f) for f in rows]
    return FilingListResponse(
        payments=entries,
        sales_tax_paid=round(float(sum((f.tax_amount_paid for f in rows), Decimal("0"))), 2),
        discounts=round(float(sum((f.discount for f in rows), Decimal("0"))), 2),
        total=len(rows),
    )


@router.get("/{filing_id}", response_model=FilingEntry, summary="Get one filing")
def get_filing(filing_id: int, db: Session = DbSession) -> FilingEntry:
    filing = db.get(Filing, filing_id)
    if filing is None:
        raise HTTPException(status_code=404, detail="Filing not found.")
    return _to_entry(filing)


def _resolve_period(
    db: Session, district_id: int, pay_period_id: Optional[int]
) -> tuple[Optional[PayPeriod], str, Optional[date]]:
    """Resolve a pay period to (period, display-name, due-date)."""
    if pay_period_id is None:
        return None, "", None
    period = db.get(PayPeriod, pay_period_id)
    if period is None or period.district_id != district_id:
        raise HTTPException(
            status_code=400, detail="Pay period does not belong to the selected state."
        )
    return period, period.name, period.due_by


def _recompute_period_completion(db: Session, period: Optional[PayPeriod]) -> None:
    """Set ``period.completed`` to True iff a closed filing references it.

    A period is "Completed" only while at least one filing with that
    ``pay_period_id`` has ``close_period=True``. Recomputed from the DB after
    any create/update/delete so the flag never goes stale.
    """
    if period is None:
        return
    has_closed = (
        db.query(Filing.id)
        .filter(Filing.pay_period_id == period.id, Filing.close_period.is_(True))
        .first()
        is not None
    )
    period.completed = has_closed


@router.post("", response_model=FilingEntry, status_code=201, summary="Record a filing")
@router.post("/", response_model=FilingEntry, status_code=201, include_in_schema=False)
def create_filing(body: FilingWrite, db: Session = DbSession) -> FilingEntry:
    if body.pay_period_id is None:
        raise HTTPException(status_code=400, detail="A pay period is required.")

    code = _district_code(body.district_id)
    nexus_state = db.query(NexusState).filter(NexusState.state == code).first()
    period, period_name, due_by = _resolve_period(db, body.district_id, body.pay_period_id)

    filing = Filing(
        nexus_state_id=nexus_state.id if nexus_state else None,
        state=code,
        district_id=body.district_id,
        pay_period_id=period.id if period else None,
        tax_period=period_name,
        due_by=due_by,
        tax_amount_paid=body.amount,
        discount=body.discount,
        filed_on=_parse_date(body.filed_on, "filed_on"),
        description=body.description,
        close_period=body.close_period,
        source=FilingSource.manual,
    )
    db.add(filing)
    # Flush so the new filing is queryable, then recompute the period's flag.
    db.flush()
    _recompute_period_completion(db, period)
    db.commit()
    db.refresh(filing)
    return _to_entry(filing)


@router.patch("/{filing_id}", response_model=FilingEntry, summary="Update a filing")
def update_filing(filing_id: int, body: FilingWrite, db: Session = DbSession) -> FilingEntry:
    filing = db.get(Filing, filing_id)
    if filing is None:
        raise HTTPException(status_code=404, detail="Filing not found.")
    _ensure_unlocked(filing)

    # State & period are locked on the edit form; only the editable fields change.
    filing.filed_on = _parse_date(body.filed_on, "filed_on")
    # NUMERIC columns are Decimal at runtime; the model's Mapped[float] annotation
    # is a known mismatch, so assigning Decimal is correct despite mypy's warning.
    filing.tax_amount_paid = body.amount  # type: ignore[assignment]
    filing.discount = body.discount  # type: ignore[assignment]
    filing.description = body.description
    filing.close_period = body.close_period
    # Recompute the period's "Completed" flag: toggling close_period here can
    # change whether the period still has any closed filing.
    period = db.get(PayPeriod, filing.pay_period_id) if filing.pay_period_id else None
    db.flush()
    _recompute_period_completion(db, period)
    db.commit()
    db.refresh(filing)
    return _to_entry(filing)


@router.delete("/{filing_id}", status_code=204, summary="Delete a filing")
def delete_filing(filing_id: int, db: Session = DbSession) -> Response:
    filing = db.get(Filing, filing_id)
    if filing is None:
        raise HTTPException(status_code=404, detail="Filing not found.")
    _ensure_unlocked(filing)
    # Capture the period before deletion so we can recompute its "Completed" flag.
    pay_period_id = filing.pay_period_id
    db.delete(filing)
    db.flush()
    period = db.get(PayPeriod, pay_period_id) if pay_period_id else None
    _recompute_period_completion(db, period)
    db.commit()
    return Response(status_code=204)
