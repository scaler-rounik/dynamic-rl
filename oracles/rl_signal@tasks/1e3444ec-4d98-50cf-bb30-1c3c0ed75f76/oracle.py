from oracle_api import run

def solve(api) -> str:
    """
    Update the current user's profile 'about' text to exactly "Out of office until Monday".
    The task simulates navigating through Settings -> Profile -> About row -> Save,
    but since the API is direct, we fetch the current user profile, check if the about
    text is already correct, and if not, update it via PUT /api/me.
    We must preserve required fields and avoid sending invalid fields like avatar_url
    if not present or invalid.
    """
    TARGET_ABOUT = "Out of office until Monday"

    # Get current user profile
    resp = api.get("/api/me")
    if not resp.ok:
        return "Failed to get current user profile"
    me = resp.body

    # Check if about is already the target text (exact match)
    current_about = me.get("about") or ""
    if current_about == TARGET_ABOUT:
        return TARGET_ABOUT  # Already set correctly

    # Prepare update body: only send allowed fields, preserving existing valid values
    # According to the PUT /api/me endpoint, allowed fields are:
    # name, about, about_emoji, username, avatar_url (must be a valid uploaded file URL)
    # We must not send avatar_url if it's missing or invalid (to avoid 422)
    update_body = {
        "id": me.get("id"),
        "service_id": me.get("service_id"),
        "kind": me.get("kind"),
        "name": me.get("name"),
        "about": TARGET_ABOUT,
        "about_emoji": me.get("about_emoji"),
        "username": me.get("username"),
    }
    # Only include avatar_url if it exists and looks like a valid uploaded file URL (heuristic)
    avatar_url = me.get("avatar_url")
    if isinstance(avatar_url, str) and avatar_url.startswith("/uploads/"):
        update_body["avatar_url"] = avatar_url

    resp = api.put("/api/me", body=update_body)
    if resp.ok:
        return TARGET_ABOUT

    # On failure, refetch and retry once if needed
    resp2 = api.get("/api/me")
    if not resp2.ok:
        return "Failed to update profile and to refetch profile"
    me2 = resp2.body
    if me2.get("about") == TARGET_ABOUT:
        return TARGET_ABOUT  # Someone else updated meanwhile

    update_body = {
        "id": me2.get("id"),
        "service_id": me2.get("service_id"),
        "kind": me2.get("kind"),
        "name": me2.get("name"),
        "about": TARGET_ABOUT,
        "about_emoji": me2.get("about_emoji"),
        "username": me2.get("username"),
    }
    avatar_url = me2.get("avatar_url")
    if isinstance(avatar_url, str) and avatar_url.startswith("/uploads/"):
        update_body["avatar_url"] = avatar_url

    resp3 = api.put("/api/me", body=update_body)
    if not resp3.ok:
        return "Failed to update profile after retry"
    return TARGET_ABOUT

if __name__ == "__main__":
    run(solve)
