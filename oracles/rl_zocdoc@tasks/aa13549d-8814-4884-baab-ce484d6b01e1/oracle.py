from oracle_api import run

def solve(api) -> str:
    """
    Set the patient's Medical insurance carrier to "Aetna" with plan "Choice POS II".
    Steps:
    - Get current insurance; if already set correctly, do nothing.
    - Otherwise, find carrier "Aetna" from insurance carriers list.
    - Find plan "Choice POS II" for that carrier.
    - PUT /api/patient/insurance with carrier_name and plan_name.
    - Confirm by re-reading insurance.
    """
    TARGET_CARRIER = "Aetna"
    TARGET_PLAN = "Choice POS II"

    # Check current insurance
    resp = api.get("/api/patient/insurance")
    if not resp.ok:
        return "Failed to get current insurance"
    current = resp.body
    if current and isinstance(current, dict):
        carrier = current.get("carrier_name", "")
        plan = current.get("plan_name", "")
        if carrier == TARGET_CARRIER and plan == TARGET_PLAN:
            return f"Insurance already set to {TARGET_CARRIER} {TARGET_PLAN}"

    # Find carrier "Aetna"
    resp = api.get("/api/directory/insurance-carriers")
    if not resp.ok:
        return "Failed to list insurance carriers"
    carriers = resp.body
    carrier_id = None
    for c in carriers:
        if c.get("name") == TARGET_CARRIER:
            carrier_id = c.get("id")
            break
    if carrier_id is None:
        return f"Carrier {TARGET_CARRIER} not found"

    # Find plan "Choice POS II" for carrier
    resp = api.get(f"/api/directory/insurance/carriers/{carrier_id}/plans")
    if not resp.ok:
        return f"Failed to get plans for carrier {TARGET_CARRIER}"
    plans_data = resp.body
    # plans are under keys "popular_plans" and "plans" (usually)
    # We must check both lists if present
    plan_name = None
    for key in ("popular_plans", "plans"):
        plans = plans_data.get(key)
        if isinstance(plans, list):
            for p in plans:
                if isinstance(p, dict) and p.get("name") == TARGET_PLAN:
                    plan_name = p.get("name")
                    break
        if plan_name is not None:
            break
    if plan_name is None:
        return f"Plan {TARGET_PLAN} not found for carrier {TARGET_CARRIER}"

    # Set insurance
    put_body = {
        "carrier_name": TARGET_CARRIER,
        "plan_name": plan_name,
        "self_pay": False,
    }
    resp = api.put("/api/patient/insurance", body=put_body)
    if not resp.ok:
        return f"Failed to set insurance to {TARGET_CARRIER} {TARGET_PLAN}"

    # Confirm set
    resp = api.get("/api/patient/insurance")
    if not resp.ok:
        return "Failed to confirm insurance after setting"
    current = resp.body
    if current and isinstance(current, dict) and current.get("carrier_name") == TARGET_CARRIER and current.get("plan_name") == TARGET_PLAN:
        return f"Insurance set to {TARGET_CARRIER} {TARGET_PLAN}"
    else:
        return "Insurance set but confirmation failed"

if __name__ == "__main__":
    run(solve)
