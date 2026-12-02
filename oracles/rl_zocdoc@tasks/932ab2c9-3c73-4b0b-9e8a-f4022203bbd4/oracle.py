from oracle_api import run

def solve(api) -> str:
    """
    Update the signed-in patient's date of birth to 1990-05-14 via the API.
    Reactively fetch current profile to check if update is needed.
    If already set, do nothing. Otherwise, PUT the new DOB.
    """
    target_dob = "1990-05-14"
    # Get current patient profile to check current DOB
    resp = api.get("/api/patient/profile")
    if not resp.ok:
        return "Failed to get profile"
    profile = resp.body
    current_dob = profile.get("date_of_birth")
    if current_dob == target_dob:
        return f"Date of birth already set to {target_dob}"
    # Update DOB
    put_resp = api.put("/api/patient/profile/date-of-birth", body={"date_of_birth": target_dob})
    if put_resp.ok:
        return f"Date of birth updated to {target_dob}"
    else:
        return f"Failed to update date of birth: {put_resp.status}"

if __name__ == "__main__":
    run(solve)
