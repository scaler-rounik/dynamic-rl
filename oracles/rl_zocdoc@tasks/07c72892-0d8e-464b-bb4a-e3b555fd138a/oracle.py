from oracle_api import run

def solve(api) -> str:
    """
    Opens the booking review page to confirm access, then updates the current user's phone number
    to '212-555-0147' via the patient profile phone update endpoint, if not already set.
    Handles None phone gracefully.
    """
    target_public_id = "b15d9bfe-c4e8-40ec-b628-50104e6f82dd"
    target_phone = "212-555-0147"

    # Step 1: GET the booking review page to simulate opening it and confirm the draft exists
    resp = api.get(f"/api/booking/reviewandbook/{target_public_id}")
    if not resp.ok:
        return "Booking review page not found."

    # Step 2: GET current patient profile to check current phone
    profile_resp = api.get("/api/patient/me")
    if not profile_resp.ok:
        return "Failed to get current patient profile."
    current_phone = profile_resp.body.get("phone")

    # Normalize phone digits only for comparison, handle None safely
    def normalize_phone(p):
        if not p:
            return ""
        return "".join(c for c in p if c.isdigit())

    if normalize_phone(current_phone) == normalize_phone(target_phone):
        # Already set correctly, no action needed
        return f"Phone number already set to {target_phone}."

    # Step 3: PUT to update phone number
    put_resp = api.put("/api/patient/profile/phone", body={"phone": target_phone})
    if not put_resp.ok:
        return "Failed to update phone number."

    # Confirm update by re-fetching profile
    confirm_resp = api.get("/api/patient/me")
    if not confirm_resp.ok:
        return "Failed to confirm phone update."
    confirmed_phone = confirm_resp.body.get("phone")
    if normalize_phone(confirmed_phone) != normalize_phone(target_phone):
        return "Phone number update did not persist."

    return f"Phone number updated to {target_phone}."

if __name__ == "__main__":
    run(solve)
