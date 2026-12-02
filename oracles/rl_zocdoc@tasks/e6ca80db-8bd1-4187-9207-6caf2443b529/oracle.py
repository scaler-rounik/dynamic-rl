from oracle_api import run

def solve(api) -> str:
    """
    Update the logged-in patient's sex to "Female" via the profile settings API.
    Steps:
    - GET /api/patient/profile to check current sex.
    - If already "Female", do nothing.
    - Else PUT /api/patient/profile/sex with {"sex": "Female"}.
    - Confirm update by re-fetching profile.
    """
    target_sex = "Female"

    # Fetch current profile
    resp = api.get("/api/patient/profile")
    if not resp.ok:
        return "Failed to fetch profile."

    profile = resp.body
    current_sex = profile.get("sex", "").strip()
    if current_sex.lower() == target_sex.lower():
        # Already set correctly
        return f"Sex is already set to {target_sex}."

    # Update sex
    put_resp = api.put("/api/patient/profile/sex", body={"sex": target_sex})
    if not put_resp.ok:
        # Possibly validation or conflict, re-check profile to confirm
        resp2 = api.get("/api/patient/profile")
        if resp2.ok and resp2.body.get("sex", "").strip().lower() == target_sex.lower():
            return f"Sex is already set to {target_sex}."
        return f"Failed to update sex to {target_sex}."

    # Confirm update
    resp_confirm = api.get("/api/patient/profile")
    if resp_confirm.ok and resp_confirm.body.get("sex", "").strip().lower() == target_sex.lower():
        return f"Sex updated to {target_sex}."
    else:
        return f"Sex update to {target_sex} not confirmed."

if __name__ == "__main__":
    run(solve)
