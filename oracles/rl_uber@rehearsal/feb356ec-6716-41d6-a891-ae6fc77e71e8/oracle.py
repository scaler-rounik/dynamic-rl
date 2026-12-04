"""
Request one UberX ride now from Dos Caminos to The Empire State Building.
- Use the pickup suggestion labeled "Dos Caminos" and destination suggestion labeled "The Empire State Building".
- Select UberX, request the ride, and leave the live ride running (do not cancel or complete).
- If a live ride for this route and product is already running, do nothing.
- React to world changes: if the ride is canceled or the slot is taken, retry as needed.
"""

from typing import Optional
from oracle_api import run

PICKUP_LABEL = "Dos Caminos"
DROPOFF_LABEL = "The Empire State Building"
PRODUCT_NAME = "UberX"
PRODUCT_IMAGE = "/uber-assets/vehicles/Sedan-160-0.png"
PHASE_DURATIONS_MS = {"DISPATCHING": 10000, "ACCEPTED": 20000, "IN_PROGRESS": 10000}

def normalize(text: Optional[str]) -> str:
    if text is None:
        return ""
    return " ".join(text.strip().lower().split())

def get_live_trip(api) -> Optional[dict]:
    """Return the ongoing trip if any, else None."""
    resp = api.get("/api/rider/trips/ongoing")
    if not resp.ok:
        return None
    trip = resp.body.get("ongoing")
    if not trip:
        return None
    # Check if it's for this route and UberX
    if (
        normalize(trip.get("vehicle_display_name", trip.get("productName", ""))) == normalize(PRODUCT_NAME)
        and isinstance(trip.get("waypoints"), list)
        and len(trip["waypoints"]) >= 2
        and normalize(trip["waypoints"][0]) == normalize(PICKUP_LABEL)
        and normalize(trip["waypoints"][-1]) == normalize(DROPOFF_LABEL)
        and normalize(trip.get("status", trip.get("startPhase", ""))) in {"dispatching", "accepted", "in_progress"}
    ):
        return trip
    # Some responses may not have waypoints, but have pickupLabel/dropoffLabel
    if (
        normalize(trip.get("productName", "")) == normalize(PRODUCT_NAME)
        and normalize(trip.get("pickupLabel", "")) == normalize(PICKUP_LABEL)
        and normalize(trip.get("dropoffLabel", "")) == normalize(DROPOFF_LABEL)
        and normalize(trip.get("status", trip.get("startPhase", ""))) in {"dispatching", "accepted", "in_progress"}
    ):
        return trip
    return None

def request_uberx_ride(api) -> bool:
    """Request a live UberX ride for the specified route. Returns True if requested or already running."""
    # Check if already running
    trip = get_live_trip(api)
    if trip:
        return True

    # Compose request body as per website_writes
    body = {
        "productName": PRODUCT_NAME,
        "productImage": PRODUCT_IMAGE,
        "fare": "$9.00",  # Fare is required and must be non-empty; value will be overwritten by backend
        "pickupLabel": PICKUP_LABEL,
        "dropoffLabel": DROPOFF_LABEL,
        "stops": [],
        "driver": "Milo H.",  # Website sends a driver, but backend will assign real one
        "vehicle": "Silver Toyota Camry",
        "licensePlate": "T7X 4K92",
        "passengerContactId": None,
        "phaseDurationsMs": PHASE_DURATIONS_MS,
        "startPhase": "DISPATCHING",
    }
    resp = api.post("/api/rider/trips/ongoing", body=body)
    if resp.ok:
        return True
    # If failed, check if someone else just took the slot (e.g., world canceled or slot taken), retry up to 5 times
    for _ in range(4):
        trip = get_live_trip(api)
        if trip:
            return True
        resp = api.post("/api/rider/trips/ongoing", body=body)
        if resp.ok:
            return True
    # Final check
    trip = get_live_trip(api)
    return bool(trip)

def solve(api):
    """
    Requests an UberX ride now from Dos Caminos to The Empire State Building, if not already running.
    Leaves the live ride running.
    """
    success = request_uberx_ride(api)
    if success:
        return "UberX ride from Dos Caminos to The Empire State Building is now running."
    else:
        return "Could not request an UberX ride from Dos Caminos to The Empire State Building."

if __name__ == "__main__":
    run(solve)
