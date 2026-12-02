from oracle_api import run

def solve(api) -> str:
    """
    Remove the enrolled dermatologist Dr. Sowmya Ravi, MD (care_team_members.id = 1)
    from the current user's care team by deleting that care team member.
    Reactively fetch the patient home page to confirm the member is present,
    then delete and confirm removal.
    """
    TARGET_ID = 1  # care_team_members.id for Dr. Sowmya Ravi, MD

    # Fetch patient home to get current care team members
    resp = api.get("/api/patient/home")
    if not resp.ok:
        return "Failed to load patient home page."

    data = resp.body
    care_team = data.get("care_team_members") or data.get("care_team") or []
    # Defensive: try keys that might hold care team members list
    if not care_team:
        # Sometimes care team members might be nested or missing
        # Try to find in top-level keys
        for key in data:
            if isinstance(data[key], list) and any(isinstance(m, dict) and m.get("id") == TARGET_ID for m in data[key]):
                care_team = data[key]
                break

    # Check if target member is present
    member_present = any(m.get("id") == TARGET_ID for m in care_team)
    if not member_present:
        # Already removed
        return "Dr. Sowmya Ravi, MD is already removed from your care team."

    # Attempt to delete the care team member
    del_resp = api.delete(f"/api/patient/care-team/{TARGET_ID}")
    if del_resp.status == 204:
        # Confirm removal by reloading patient home
        confirm_resp = api.get("/api/patient/home")
        if confirm_resp.ok:
            confirm_data = confirm_resp.body
            confirm_care_team = confirm_data.get("care_team_members") or confirm_data.get("care_team") or []
            if not any(m.get("id") == TARGET_ID for m in confirm_care_team):
                return "Dr. Sowmya Ravi, MD has been removed from your care team."
            else:
                return "Failed to remove Dr. Sowmya Ravi, MD from your care team."
        else:
            return "Removed Dr. Sowmya Ravi, MD but failed to confirm removal."
    elif del_resp.status == 404:
        # Member not found, treat as already removed
        return "Dr. Sowmya Ravi, MD is already removed from your care team."
    else:
        return f"Failed to remove Dr. Sowmya Ravi, MD: HTTP {del_resp.status}"

if __name__ == "__main__":
    run(solve)
