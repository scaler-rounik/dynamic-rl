from oracle_api import run

def solve(api) -> str:
    """
    Uncheck the "Zocdoc news and offers" email preference for the current user
    by fetching current settings, updating only that field to False if needed,
    and saving the change. Do not alter other preferences.
    """
    # Get current settings
    resp = api.get("/api/patient/settings")
    if not resp.ok:
        return "Failed to get current settings"
    settings = resp.body

    # Check if "notif_zocdoc_news_offers" is already False (unchecked)
    if not settings.get("notif_zocdoc_news_offers", True):
        return "Zocdoc news and offers email preference already unchecked"

    # Update only notif_zocdoc_news_offers to False
    update_body = {"notif_zocdoc_news_offers": False}
    resp2 = api.put("/api/patient/settings", body=update_body)
    if not resp2.ok:
        # Possibly concurrent change, re-check
        resp_retry = api.get("/api/patient/settings")
        if resp_retry.ok and not resp_retry.body.get("notif_zocdoc_news_offers", True):
            return "Zocdoc news and offers email preference already unchecked"
        return "Failed to update Zocdoc news and offers email preference"

    return "Zocdoc news and offers email preference unchecked successfully"

if __name__ == "__main__":
    run(solve)
