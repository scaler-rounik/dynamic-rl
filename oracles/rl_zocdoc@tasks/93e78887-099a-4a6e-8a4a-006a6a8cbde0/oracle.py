from oracle_api import run

def solve(api) -> str:
    """
    Marks the 'Annual checkup' well guide item as done with last visit June 2024.
    Reactive approach: fetch current well guide items, find the target item by id=1,
    check if already done with last_visit_month=6 and last_visit_year=2024,
    if not, POST to complete endpoint with month=6 and year=2024.
    """
    # Fetch well guide items
    resp = api.get("/api/patient/well-guide")
    if not resp.ok:
        return "Failed to fetch well guide items"
    data = resp.body
    items = data.get("items", [])
    # Find the annual checkup item by id=1
    target = None
    for item in items:
        if item.get("id") == 1:
            target = item
            break
    if target is None:
        return "Annual checkup item not found"
    # Check if already done with last visit June 2024
    if (target.get("status") == "done" and
        target.get("last_visit_month") == 6 and
        target.get("last_visit_year") == 2024):
        return "Annual checkup already marked done with June 2024 visit"
    # Otherwise, mark as done with last visit June 2024
    post_resp = api.post(f"/api/patient/well-guide/1/complete", body={"month": 6, "year": 2024})
    if not post_resp.ok:
        # Possibly the item changed, re-fetch and check again
        resp2 = api.get("/api/patient/well-guide")
        if resp2.ok:
            items2 = resp2.body.get("items", [])
            for item in items2:
                if item.get("id") == 1:
                    if (item.get("status") == "done" and
                        item.get("last_visit_month") == 6 and
                        item.get("last_visit_year") == 2024):
                        return "Annual checkup already marked done with June 2024 visit"
                    else:
                        return "Failed to mark annual checkup done"
        return "Failed to mark annual checkup done"
    return "Annual checkup marked done with last visit June 2024"

if __name__ == "__main__":
    run(solve)
