from oracle_api import run
from datetime import datetime

def solve(api) -> str:
    """
    Book an appointment draft with Dr. Arash Nassim Yazd, MD by:
    - Finding the next available day with slots (starting from today 2026-07-23)
    - Fetching available slots for that day
    - Creating a booking draft with the first available slot (no reason chosen)
    - If the chosen slot is taken meanwhile, retry with another slot or another day
    - Return the review-and-book page URL (not confirming the booking)
    Reacts to dynamic changes by always fetching fresh availability and slots.
    """
    provider_slug = "arash-nassim-yazd-md-684606"
    today = datetime(2026, 7, 23)
    max_weeks = 14  # search up to 14 weeks ahead

    for week_offset in range(max_weeks):
        avail_resp = api.get(f"/api/directory/providers/{provider_slug}/availability", query={"week_offset": week_offset})
        if not avail_resp.ok:
            continue
        avail_list = avail_resp.body
        if not isinstance(avail_list, list):
            continue
        for day_info in avail_list:
            if day_info.get("slot_count", 0) > 0:
                day_str = day_info.get("date")
                if not day_str:
                    continue
                # Fetch slots for this day
                slots_resp = api.get(f"/api/directory/providers/{provider_slug}/slots", query={"slot_date": day_str})
                if not slots_resp.ok:
                    continue
                slots = slots_resp.body
                if not isinstance(slots, list) or not slots:
                    continue
                # Try slots one by one until draft creation succeeds
                for slot in slots:
                    slot_id = slot.get("id")
                    if not slot_id:
                        continue
                    draft_resp = api.post("/api/booking/drafts", body={
                        "provider_slug": provider_slug,
                        "slot_id": slot_id,
                    })
                    if draft_resp.ok:
                        public_id = draft_resp.body.get("public_id")
                        if public_id:
                            return f"/booking/reviewandbook/{public_id}"
                    # If failed (e.g. slot taken), try next slot
                # No slot worked on this day, continue to next day
    # No slots found or draft creation failed
    return "No available slots to create a booking draft for Dr. Arash Nassim Yazd, MD."

if __name__ == "__main__":
    run(solve)
