"""Seeder for mileage vehicles and trips (FR-050)."""

from __future__ import annotations

# Single source of truth for the rates, so seeded amounts always agree with
# what the API derives for trips created through the UI.
from app.api.mileage import FALLBACK_RATE, STANDARD_RATES
from scripts.seeds.quickbooks_seed import load_json
from sqlalchemy.orm import Session


def _rate_for(trip_date: str) -> float:
    try:
        return STANDARD_RATES.get(int(trip_date[:4]), FALLBACK_RATE)
    except (ValueError, IndexError):
        return FALLBACK_RATE


def seed_mileage(db: Session, company_id: int) -> None:
    """Seed vehicles and trips from mileage.json."""
    from app.models.mileage import MileageEntry, Vehicle

    existing = (
        db.query(MileageEntry).filter(MileageEntry.company_id == company_id).count()
    )
    if existing > 0:
        print(f"    Mileage already seeded ({existing} trips), skipping")
        return

    data = load_json("mileage.json")
    if not data:
        return

    vehicles_by_name: dict[str, Vehicle] = {}
    for row in data.get("vehicles", []):
        name = (row.get("name") or "").strip()
        if not name:
            continue
        vehicle = (
            db.query(Vehicle)
            .filter(Vehicle.company_id == company_id, Vehicle.name == name)
            .first()
        )
        if not vehicle:
            vehicle = Vehicle(
                company_id=company_id,
                name=name,
                year=row.get("year"),
                make=row.get("make"),
                model=row.get("model"),
                ownership=row.get("ownership", "Owned"),
            )
            db.add(vehicle)
            db.flush()
        vehicles_by_name[name] = vehicle

    trip_count = 0
    for row in data.get("trips", []):
        trip_date = (row.get("tripDate") or "").strip()
        distance = float(row.get("distance") or 0)
        if not trip_date or distance <= 0:
            continue

        purpose = row.get("purpose", "business")
        rate = _rate_for(trip_date)
        vehicle = vehicles_by_name.get(row.get("vehicleName") or "")

        db.add(
            MileageEntry(
                company_id=company_id,
                trip_date=trip_date,
                distance=distance,
                rate=rate,
                amount=round(distance * rate, 2) if purpose == "business" else 0.0,
                purpose=purpose,
                from_location=row.get("fromLocation"),
                to_location=row.get("toLocation"),
                description=row.get("description"),
                vehicle_id=vehicle.id if vehicle else None,
                is_round_trip=bool(row.get("isRoundTrip")),
                status=row.get("status", "reviewed"),
            )
        )
        trip_count += 1

    db.flush()
    print(f"    Seeded {len(vehicles_by_name)} vehicles, {trip_count} trips")
