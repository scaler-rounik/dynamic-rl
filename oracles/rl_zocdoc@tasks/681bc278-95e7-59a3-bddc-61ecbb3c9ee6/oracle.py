from oracle_api import run

def solve(api) -> str:
    """
    Save the provider 'Dr. Michael Perry, FACOG, MD' by:
    - Fetching the provider data by slug from the starting page path.
    - Checking if the provider is already saved for the current user.
    - If not saved, POST to /api/patient/saved with provider_id.
    - Confirm success by re-checking saved providers or relying on POST success.
    Return a confirmation string.
    """
    # Extract slug from starting page path
    slug = "michael-perry-facog-md-14074"

    # Get provider info to confirm provider_id and name
    resp = api.get(f"/api/directory/providers/{slug}")
    if not resp.ok:
        return "Failed to load provider profile."
    provider = resp.body
    provider_id = provider.get("id")
    if not provider_id:
        return "Provider ID not found."

    # Check if provider already saved by listing saved providers
    saved_resp = api.get("/api/patient/saved")
    if not saved_resp.ok:
        return "Failed to get saved providers."
    saved_list = saved_resp.body or []
    for saved in saved_list:
        if saved.get("provider", {}).get("id") == provider_id:
            # Already saved
            return f"Provider '{provider['full_name']}' is already saved."

    # Not saved yet, save provider
    post_resp = api.post("/api/patient/saved", body={"provider_id": provider_id})
    if post_resp.status == 201:
        # Confirm saved by re-checking saved providers
        saved_resp2 = api.get("/api/patient/saved")
        if saved_resp2.ok:
            saved_list2 = saved_resp2.body or []
            for saved in saved_list2:
                if saved.get("provider", {}).get("id") == provider_id:
                    return f"Provider '{provider['full_name']}' saved successfully."
        # If confirmation fails, still return success as POST succeeded
        return f"Provider '{provider['full_name']}' saved successfully."
    elif post_resp.status == 409:
        # Conflict means already saved concurrently
        return f"Provider '{provider['full_name']}' is already saved."
    else:
        return f"Failed to save provider '{provider['full_name']}'."

if __name__ == "__main__":
    run(solve)
