from oracle_api import run

def solve(api) -> str:
    """
    Update the logged-in patient's mailing address to the specified values.
    Reactive approach: fetch current profile, check if address matches target,
    if not, update via PUT /api/patient/profile/address.
    """
    target_address = {
        "street": "250 West 15th Street",
        "apt": "4B",
        "city": "New York",
        "state": "NY",
        "zip": "10011",
    }

    # Get current profile to check existing address
    resp = api.get("/api/patient/profile")
    if not resp.ok:
        return "Failed to get profile"

    profile = resp.body
    current_address = profile.get("address") or {}

    # Check if address already matches target exactly
    if all(current_address.get(k, "") == v for k, v in target_address.items()):
        return "Mailing address already updated"

    # Update address
    put_resp = api.put("/api/patient/profile/address", body=target_address)
    if not put_resp.ok:
        return "Failed to update mailing address"

    # Confirm update by refetching profile
    confirm_resp = api.get("/api/patient/profile")
    if not confirm_resp.ok:
        return "Failed to confirm updated address"

    updated_address = confirm_resp.body.get("address") or {}
    if all(updated_address.get(k, "") == v for k, v in target_address.items()):
        return "Mailing address updated successfully"
    else:
        return "Mailing address update failed"

if __name__ == "__main__":
    run(solve)
