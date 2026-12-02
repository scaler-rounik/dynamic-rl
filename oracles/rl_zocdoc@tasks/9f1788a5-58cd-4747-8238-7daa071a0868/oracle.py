from oracle_api import run

def solve(api) -> str:
    """
    Remove Dr. Alan Shah (provider_id 122) from the current user's saved providers list.
    The solution:
    - Checks the saved providers list.
    - If Dr. Alan Shah is saved, sends DELETE /api/patient/saved/by-provider/122 to unsave.
    - If already unsaved, does nothing.
    - Returns a confirmation message.
    """
    TARGET_PROVIDER_ID = 122

    # Get current saved providers
    resp = api.get("/api/patient/saved")
    if not resp.ok:
        return "Failed to get saved providers."

    saved_providers = resp.body or []
    # Check if Dr. Alan Shah is saved
    is_saved = any(sp.get("provider", {}).get("id") == TARGET_PROVIDER_ID for sp in saved_providers)

    if not is_saved:
        # Already unsaved
        return "Dr. Alan Shah is already not in your saved providers."

    # Attempt to unsave Dr. Alan Shah
    del_resp = api.delete(f"/api/patient/saved/by-provider/{TARGET_PROVIDER_ID}")
    if del_resp.status == 204:
        return "Dr. Alan Shah has been removed from your saved providers."
    elif del_resp.status == 404:
        # Possibly already unsaved by concurrent change
        return "Dr. Alan Shah is already not in your saved providers."
    else:
        # Unexpected failure
        return f"Failed to remove Dr. Alan Shah from saved providers (status {del_resp.status})."

if __name__ == "__main__":
    run(solve)
