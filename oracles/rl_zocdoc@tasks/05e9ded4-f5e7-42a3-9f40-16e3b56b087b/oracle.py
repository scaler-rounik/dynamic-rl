"""Book an appointment draft with Dr. Arash Nassim Yazd, MD by choosing the earliest available slot.

Steps:
- Get provider availability to find a day with slots.
- Get slots for that day.
- Pick the earliest slot (in-person or video).
- Create a booking draft with that slot.
- Confirm draft creation by fetching the review-and-book page.
- Return a success message or a no-availability message.
"""

from oracle_api import run


def solve(api) -> str:
    provider_slug = "arash-nassim-yazd-md-684606"
    # 1. Get provider availability to find a day with slots
    resp = api.get(f"/api/directory/providers/{provider_slug}/availability")
    if not resp.ok:
        return "Failed to get provider availability"
    availability = resp.body
    # Find first day with at least one slot
    day_with_slots = None
    for day in availability:
        if day.get("slot_count", 0) > 0:
            day_with_slots = day["date"]
            break
    if not day_with_slots:
        return "No available slots found for Dr. Arash Nassim Yazd, MD"

    # 2. Get slots for that day
    resp = api.get(f"/api/directory/providers/{provider_slug}/slots", query={"slot_date": day_with_slots})
    if not resp.ok:
        return "Failed to get slots for the chosen day"
    slots = resp.body
    if not slots:
        return "No slots available on the chosen day"

    # 3. Pick the earliest slot (slots are usually sorted by time ascending)
    slot = slots[0]
    slot_id = slot["id"]

    # 4. Create a booking draft with that slot
    post_body = {"provider_slug": provider_slug, "slot_id": slot_id}
    resp = api.post("/api/booking/drafts", body=post_body)
    if not resp.ok:
        # Possibly slot taken or conflict, try next slots if any
        for slot in slots[1:]:
            slot_id = slot["id"]
            post_body["slot_id"] = slot_id
            resp = api.post("/api/booking/drafts", body=post_body)
            if resp.ok:
                break
        else:
            return "Failed to create booking draft for any available slot"

    draft_public_id = resp.body.get("public_id")
    if not draft_public_id:
        return "Booking draft creation response missing public_id"

    # 5. Confirm draft creation by fetching the review-and-book page
    resp = api.get(f"/api/booking/reviewandbook/{draft_public_id}")
    if not resp.ok:
        return "Failed to load review-and-book page after draft creation"

    # 6. Return success message
    return f"Booking draft created for Dr. Arash Nassim Yazd, MD with slot id {slot_id}"


if __name__ == "__main__":
    run(solve)
