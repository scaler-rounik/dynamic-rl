"""Mileage tracking API routes (FR-050)."""

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app import clock
from app.api.deps import DbSession
from app.models.mileage import MileageEntry, Vehicle
from app.schemas.mileage import (
    MileageEntryCreate,
    MileageEntryList,
    MileageEntryResponse,
    MileageEntryUpdate,
    MileageSummary,
    TaxYearList,
    VehicleCreate,
    VehicleList,
    VehicleResponse,
    VehicleUpdate,
)

router = APIRouter(prefix="/mileage", tags=["mileage"])

DEFAULT_COMPANY_ID = 1

#: Standard business mileage rate per year, as shown in the reference header.
STANDARD_RATES: dict[int, float] = {
    2026: 0.725,
    2025: 0.70,
    2024: 0.67,
    2023: 0.655,
}
FALLBACK_RATE = 0.725

#: Only business trips generate a deduction.
DEDUCTIBLE_PURPOSES = {"business"}

#: Trips QuickBooks hasn't had confirmed as business or personal yet.
UNREVIEWED_STATUS = "automatic"


def _rate_for(trip_date: str) -> float:
    """Standard rate for the trip's year."""
    try:
        year = int(trip_date[:4])
    except (ValueError, IndexError):
        return FALLBACK_RATE
    return STANDARD_RATES.get(year, FALLBACK_RATE)


def _deduction(entry: MileageEntry) -> float:
    if entry.purpose not in DEDUCTIBLE_PURPOSES:
        return 0.0
    rate = entry.rate if entry.rate is not None else _rate_for(entry.trip_date)
    return round(entry.distance * rate, 2)


def _apply_derived_fields(entry: MileageEntry) -> None:
    """Fill the rate/amount the trip is worth, so reads stay consistent."""
    if entry.rate is None:
        entry.rate = _rate_for(entry.trip_date)
    entry.amount = _deduction(entry)


def _to_response(entry: MileageEntry) -> MileageEntryResponse:
    payload = MileageEntryResponse.model_validate(entry)
    payload.vehicle_name = entry.vehicle.name if entry.vehicle else None
    return payload


def _summarize(entries: list[MileageEntry], tax_year: int) -> MileageSummary:
    """Build the overview-card totals.

    Reviewed and unreviewed deductions are reported separately and never
    overlap: the headline figure is what the confirmed business trips are
    worth, and the unreviewed figure is what is still waiting to be classified.
    """
    unreviewed = [e for e in entries if e.status == UNREVIEWED_STATUS]
    reviewed = [e for e in entries if e.status != UNREVIEWED_STATUS]
    reviewed_business = [e for e in reviewed if e.purpose in DEDUCTIBLE_PURPOSES]

    now = clock.now()
    this_month_prefix = f"{tax_year:04d}-{now.month:02d}"
    business_this_month = [
        e for e in reviewed_business if e.trip_date.startswith(this_month_prefix)
    ]

    business_miles = sum(e.distance for e in reviewed_business)
    personal_miles = sum(
        e.distance for e in reviewed if e.purpose not in DEDUCTIBLE_PURPOSES
    )

    return MileageSummary(
        tax_year=tax_year,
        total_miles=round(sum(e.distance for e in entries), 2),
        business_miles=round(business_miles, 2),
        personal_miles=round(personal_miles, 2),
        potential_deduction=round(sum(_deduction(e) for e in reviewed_business), 2),
        trip_count=len(entries),
        unreviewed_count=len(unreviewed),
        unreviewed_deduction=round(sum(_deduction(e) for e in unreviewed), 2),
        business_trips_this_month=len(business_this_month),
        current_month_name=now.strftime("%B"),
        rate_per_mile=STANDARD_RATES.get(tax_year, FALLBACK_RATE),
    )


def _business_miles_by_vehicle(db: Session, tax_year: int) -> dict[int, float]:
    """Business miles logged per vehicle in the tax year — the card subtitle."""
    rows = (
        db.query(MileageEntry)
        .filter(
            MileageEntry.company_id == DEFAULT_COMPANY_ID,
            MileageEntry.purpose.in_(DEDUCTIBLE_PURPOSES),
            MileageEntry.trip_date.startswith(f"{tax_year:04d}-"),
            MileageEntry.vehicle_id.isnot(None),
        )
        .all()
    )
    totals: dict[int, float] = {}
    for entry in rows:
        if entry.vehicle_id is None:
            continue
        totals[entry.vehicle_id] = round(totals.get(entry.vehicle_id, 0.0) + entry.distance, 2)
    return totals


def _vehicle_response(vehicle: Vehicle, business_miles: float) -> VehicleResponse:
    payload = VehicleResponse.model_validate(vehicle)
    payload.business_miles = business_miles
    return payload


@router.get("/vehicles", response_model=VehicleList)
def list_vehicles(db: Session = DbSession) -> VehicleList:
    """List vehicles — primary first, then by name."""
    items = (
        db.query(Vehicle)
        .filter(Vehicle.company_id == DEFAULT_COMPANY_ID)
        .order_by(Vehicle.is_primary.desc(), Vehicle.name.asc())
        .all()
    )
    miles = _business_miles_by_vehicle(db, _current_tax_year())
    return VehicleList(
        vehicles=[_vehicle_response(v, miles.get(v.id, 0.0)) for v in items],
        total=len(items),
    )


@router.post("/vehicles", response_model=VehicleResponse, status_code=201)
def create_vehicle(body: VehicleCreate, db: Session = DbSession) -> VehicleResponse:
    """Add a vehicle. The first vehicle a company has is its primary."""
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Vehicle name is required")

    existing = (
        db.query(Vehicle).filter(Vehicle.company_id == DEFAULT_COMPANY_ID).count()
    )
    make_primary = body.is_primary or existing == 0
    if make_primary:
        _clear_primary(db)

    vehicle = Vehicle(
        company_id=DEFAULT_COMPANY_ID,
        name=name,
        year=body.year,
        make=body.make,
        model=body.model,
        vehicle_type=body.vehicle_type,
        ownership=body.ownership,
        is_primary=make_primary,
        purchase_date=body.purchase_date,
        service_date=body.service_date,
        tax_year=body.tax_year or _current_tax_year(),
        is_active=body.is_active,
    )
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    return _vehicle_response(vehicle, 0.0)


def _clear_primary(db: Session) -> None:
    """A company has exactly one primary vehicle, so demote the current one."""
    db.query(Vehicle).filter(
        Vehicle.company_id == DEFAULT_COMPANY_ID,
        Vehicle.is_primary.is_(True),
    ).update({Vehicle.is_primary: False})


@router.patch("/vehicles/{vehicle_id}", response_model=VehicleResponse)
def update_vehicle(
    vehicle_id: int, body: VehicleUpdate, db: Session = DbSession
) -> VehicleResponse:
    """Edit a vehicle; omitted fields keep their current value."""
    vehicle = (
        db.query(Vehicle)
        .filter(Vehicle.id == vehicle_id, Vehicle.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    updates = body.model_dump(exclude_unset=True)
    if updates.get("is_primary"):
        _clear_primary(db)
    for field, value in updates.items():
        setattr(vehicle, field, value)

    db.commit()
    db.refresh(vehicle)
    miles = _business_miles_by_vehicle(db, _current_tax_year())
    return _vehicle_response(vehicle, miles.get(vehicle.id, 0.0))


@router.delete("/vehicles/{vehicle_id}")
def delete_vehicle(vehicle_id: int, db: Session = DbSession) -> dict[str, object]:
    """Delete a vehicle, detaching it from any trips that reference it."""
    vehicle = (
        db.query(Vehicle)
        .filter(
            Vehicle.id == vehicle_id,
            Vehicle.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    db.query(MileageEntry).filter(MileageEntry.vehicle_id == vehicle_id).update(
        {MileageEntry.vehicle_id: None}
    )
    db.delete(vehicle)
    db.commit()
    return {"success": True, "id": vehicle_id}


def _current_tax_year() -> int:
    return clock.now().year


@router.get("/tax-years", response_model=TaxYearList)
def list_tax_years(db: Session = DbSession) -> TaxYearList:
    """Years offered by the Tax Year picker: every year with trips, plus this one."""
    dates = (
        db.query(MileageEntry.trip_date)
        .filter(MileageEntry.company_id == DEFAULT_COMPANY_ID)
        .all()
    )
    years = {_current_tax_year()}
    for (trip_date,) in dates:
        try:
            years.add(int(trip_date[:4]))
        except (ValueError, IndexError):
            continue
    return TaxYearList(tax_years=sorted(years, reverse=True))


@router.get("/summary", response_model=MileageSummary)
def get_mileage_summary(
    tax_year: int | None = Query(default=None),
    db: Session = DbSession,
) -> MileageSummary:
    """Overview-card totals for a tax year, independent of the active tab."""
    year = tax_year or _current_tax_year()
    items = (
        db.query(MileageEntry)
        .filter(
            MileageEntry.company_id == DEFAULT_COMPANY_ID,
            MileageEntry.trip_date.startswith(f"{year:04d}-"),
        )
        .all()
    )
    return _summarize(items, year)


@router.get("", response_model=MileageEntryList)
def list_mileage_entries(
    tax_year: int | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    purpose: str | None = Query(default=None),
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    vehicle_id: int | None = Query(default=None),
    db: Session = DbSession,
) -> MileageEntryList:
    """List trips, newest first."""
    query = (
        db.query(MileageEntry)
        .options(joinedload(MileageEntry.vehicle))
        .filter(MileageEntry.company_id == DEFAULT_COMPANY_ID)
    )
    if tax_year is not None:
        query = query.filter(MileageEntry.trip_date.startswith(f"{tax_year:04d}-"))
    if start_date:
        query = query.filter(MileageEntry.trip_date >= start_date)
    if end_date:
        query = query.filter(MileageEntry.trip_date <= end_date)
    if purpose and purpose != "all":
        query = query.filter(MileageEntry.purpose == purpose)
    if status and status != "all":
        query = query.filter(MileageEntry.status == status)
    if vehicle_id is not None:
        query = query.filter(MileageEntry.vehicle_id == vehicle_id)
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                MileageEntry.description.ilike(term),
                MileageEntry.from_location.ilike(term),
                MileageEntry.to_location.ilike(term),
            )
        )

    items = query.order_by(
        MileageEntry.trip_date.desc(), MileageEntry.id.desc()
    ).all()

    return MileageEntryList(
        mileage_entries=[_to_response(e) for e in items],
        total=len(items),
    )


@router.post("", response_model=MileageEntryResponse, status_code=201)
def create_mileage_entry(
    body: MileageEntryCreate, db: Session = DbSession
) -> MileageEntryResponse:
    """Log a trip."""
    if body.distance <= 0:
        raise HTTPException(status_code=400, detail="Distance must be greater than 0")

    entry = MileageEntry(
        company_id=DEFAULT_COMPANY_ID,
        employee_id=body.employee_id,
        trip_date=body.trip_date,
        distance=body.distance,
        rate=body.rate,
        purpose=body.purpose,
        from_location=body.from_location,
        to_location=body.to_location,
        description=body.description,
        vehicle_id=body.vehicle_id,
        is_round_trip=body.is_round_trip,
        status=body.status,
    )
    _apply_derived_fields(entry)
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return _to_response(entry)


@router.get("/{entry_id}", response_model=MileageEntryResponse)
def get_mileage_entry(entry_id: int, db: Session = DbSession) -> MileageEntryResponse:
    """Get a single trip."""
    entry = _require_entry(entry_id, db)
    return _to_response(entry)


@router.patch("/{entry_id}", response_model=MileageEntryResponse)
def update_mileage_entry(
    entry_id: int, body: MileageEntryUpdate, db: Session = DbSession
) -> MileageEntryResponse:
    """Update a trip; omitted fields keep their current value."""
    entry = _require_entry(entry_id, db)

    updates = body.model_dump(exclude_unset=True)
    if "distance" in updates and updates["distance"] is not None and updates["distance"] <= 0:
        raise HTTPException(status_code=400, detail="Distance must be greater than 0")

    for field, value in updates.items():
        setattr(entry, field, value)

    # A changed date or purpose changes what the trip is worth; re-derive unless
    # the caller set an explicit rate in this same request.
    if "rate" not in updates:
        entry.rate = None
    _apply_derived_fields(entry)

    db.commit()
    db.refresh(entry)
    return _to_response(entry)


@router.delete("/{entry_id}")
def delete_mileage_entry(entry_id: int, db: Session = DbSession) -> dict[str, object]:
    """Delete a trip."""
    entry = _require_entry(entry_id, db)
    db.delete(entry)
    db.commit()
    return {"success": True, "id": entry_id}


def _require_entry(entry_id: int, db: Session) -> MileageEntry:
    entry = (
        db.query(MileageEntry)
        .options(joinedload(MileageEntry.vehicle))
        .filter(
            MileageEntry.id == entry_id,
            MileageEntry.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not entry:
        raise HTTPException(status_code=404, detail="Mileage entry not found")
    return entry
