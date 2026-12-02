from oracle_api import run

def solve(api) -> str:
    """
    Enable the autofill permission for the logged-in patient by:
    1. Fetching current settings from /api/patient/settings.
    2. If autofill_enabled is already True, do nothing.
    3. Otherwise, send a PUT to /api/patient/settings with autofill_enabled=True.
    4. Confirm success by re-fetching or checking response.
    """
    # Get current settings
    resp = api.get("/api/patient/settings")
    if not resp.ok:
        return "Failed to load settings."
    settings = resp.body
    if settings.get("autofill_enabled") is True:
        return "Autofill permission is already enabled."
    # Enable autofill
    resp2 = api.put("/api/patient/settings", body={"autofill_enabled": True})
    if not resp2.ok:
        # Possibly concurrent change, re-check
        resp3 = api.get("/api/patient/settings")
        if resp3.ok and resp3.body.get("autofill_enabled") is True:
            return "Autofill permission is already enabled."
        return "Failed to enable autofill permission."
    # Confirm enabled
    if resp2.body.get("autofill_enabled") is True:
        return "Autofill permission enabled successfully."
    # Fallback: re-check
    resp4 = api.get("/api/patient/settings")
    if resp4.ok and resp4.body.get("autofill_enabled") is True:
        return "Autofill permission enabled successfully."
    return "Failed to confirm autofill permission enabled."

if __name__ == "__main__":
    run(solve)
