from oracle_api import run

def solve(api) -> str:
    """
    Marks the 'Skin check' well guide item (id=2) as done by completing it with last visit date July 2025.
    If already done, does nothing. Uses /api/patient/well-guide to find current status and /complete to mark done.
    """
    ITEM_ID = 2
    # Get current well guide items
    resp = api.get("/api/patient/well-guide")
    if not resp.ok:
        return "Failed to load Well Guide"
    items = resp.body.get("items", [])
    skin_check = next((item for item in items if item.get("id") == ITEM_ID), None)
    if not skin_check:
        return "Skin check item not found"
    if skin_check.get("status") == "done":
        return "Skin check already marked done"
    # Mark as done with last visit date July 2025
    body = {"month": 7, "year": 2025}
    resp = api.post(f"/api/patient/well-guide/{ITEM_ID}/complete", body=body)
    if not resp.ok:
        return f"Failed to mark Skin check done: {resp.status}"
    # Confirm done
    resp = api.get("/api/patient/well-guide")
    if not resp.ok:
        return "Failed to reload Well Guide after marking done"
    items = resp.body.get("items", [])
    skin_check = next((item for item in items if item.get("id") == ITEM_ID), None)
    if skin_check and skin_check.get("status") == "done":
        return "Skin check marked done"
    return "Skin check not marked done after update"

if __name__ == "__main__":
    run(solve)
