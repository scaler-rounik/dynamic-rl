from oracle_api import run

def solve(api) -> str:
    """
    Adds the contact 'Valentim Santos' (user_id 'u-p20') to the group chat 'Family ❤️' (conversation_id 'g-family').
    It first checks if 'u-p20' is already an active member of 'g-family' to avoid duplicate addition.
    If not a member, it calls the API to add 'u-p20' to the group members.
    If the addition fails due to concurrency or state changes, it re-checks membership and retries if possible.
    Returns a confirmation string if successful, or a failure notice if no addition was possible.
    """
    conversation_id = "g-family"
    user_id = "u-p20"

    # Helper to check if user is active member of the group
    def is_active_member():
        resp = api.get(f"/api/conversations/{conversation_id}")
        if not resp.ok:
            return False
        members = resp.body.get("members") or []
        for m in members:
            if m.get("user_id") == user_id and not m.get("has_left", False):
                return True
        return False

    # If already member, no action needed
    if is_active_member():
        return "Valentim Santos is already a member of the Family ❤️ group."

    # Try to add the member
    add_resp = api.post(f"/api/conversations/{conversation_id}/members", body={"member_ids": [user_id]})
    if add_resp.ok:
        # Confirm addition succeeded by re-checking
        if is_active_member():
            return "Valentim Santos was successfully added to the Family ❤️ group."
        else:
            # Unexpected: addition call succeeded but member not found
            return "Failed to confirm addition of Valentim Santos to the Family ❤️ group."
    else:
        # If failed, re-check if member got added meanwhile
        if is_active_member():
            return "Valentim Santos is already a member of the Family ❤️ group."
        else:
            # No way to add member now
            return "Could not add Valentim Santos to the Family ❤️ group."

if __name__ == "__main__":
    run(solve)
