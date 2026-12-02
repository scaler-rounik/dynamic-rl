from oracle_api import run

def solve(api) -> str:
    """
    Update the logged-in patient's legal name to First name "Elizabeth" and Last name "Carter".
    Reactive approach: first get current profile, check if update needed, then PUT update.
    """
    target_first = "Elizabeth"
    target_last = "Carter"

    # Get current profile to check current name
    resp = api.get("/api/patient/profile")
    if not resp.ok:
        return "Failed to get profile"

    profile = resp.body
    current_first = profile.get("first_name", "")
    current_last = profile.get("last_name", "")

    # If already updated, do nothing
    if current_first == target_first and current_last == target_last:
        return f"Name already updated to {target_first} {target_last}"

    # Update name
    put_resp = api.put("/api/patient/profile/name", body={"first_name": target_first, "last_name": target_last})
    if not put_resp.ok:
        # If update failed, re-fetch profile to confirm if update happened anyway
        resp2 = api.get("/api/patient/profile")
        if resp2.ok:
            profile2 = resp2.body
            if profile2.get("first_name") == target_first and profile2.get("last_name") == target_last:
                return f"Name updated to {target_first} {target_last}"
        return "Failed to update name"

    return f"Name updated to {target_first} {target_last}"

if __name__ == "__main__":
    run(solve)
