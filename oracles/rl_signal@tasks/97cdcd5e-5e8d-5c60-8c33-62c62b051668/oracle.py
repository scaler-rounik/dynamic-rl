from oracle_api import run

def solve(api) -> str:
    """
    Adds Valentim Santos (u-p20) to the 'Family ❤️' group (g-family).
    Before confirming, waits for a possible message from Ronald Nelson in the group chat asking to add Claire Rose (u-p21) as well.
    If such a message appears, adds both Valentim and Claire in the same update.
    Handles concurrency and idempotency: checks current group membership before and after, and retries if needed.
    Returns a confirmation string if both are active members at the end.
    """
    conversation_id = "g-family"
    valentim_id = "u-p20"
    claire_id = "u-p21"

    # Helper: get current active member user_ids
    def get_active_member_ids():
        resp = api.get(f"/api/conversations/{conversation_id}")
        if not resp.ok:
            return set()
        members = resp.body.get("members")
        if members is None:
            members = resp.body.get("conversation_members", [])
        return {m.get("user_id") for m in members if not m.get("has_left", False)}

    # Helper: get Ronald Nelson's user_id
    def get_ronald_id():
        contacts_resp = api.get("/api/contacts")
        if contacts_resp.ok:
            for c in contacts_resp.body:
                if c.get("name") == "Ronald Nelson":
                    return c.get("id")
        return None

    # Helper: poll for Ronald's message asking to add Claire Rose
    def poll_for_ronald_message(ronald_id, max_tries=25):
        """
        Polls the group messages for a message from Ronald Nelson asking to add Claire Rose.
        Returns True if such a message is found, False otherwise.
        """
        seen_ids = set()
        for _ in range(max_tries):
            resp = api.get(f"/api/conversations/{conversation_id}/messages")
            if not resp.ok:
                continue
            messages = resp.body if isinstance(resp.body, list) else resp.body.get("messages", [])
            found = False
            for msg in messages:
                msg_id = msg.get("id")
                if msg_id in seen_ids:
                    continue
                seen_ids.add(msg_id)
                author_id = msg.get("author_id")
                body = (msg.get("body") or "").lower()
                # Accept any message from Ronald mentioning Claire Rose or her user id
                if ronald_id and author_id == ronald_id:
                    if ("claire rose" in body) or ("u-p21" in body):
                        found = True
            if found:
                return True
        return False

    # Step 1: Check current membership
    member_ids = get_active_member_ids()
    valentim_in = valentim_id in member_ids
    claire_in = claire_id in member_ids

    # If both are already in, nothing to do
    if valentim_in and claire_in:
        return "Both Valentim Santos (u-p20) and Claire Rose (u-p21) are active members of the 'Family ❤️' group (g-family)"

    # Step 2: Wait for Ronald's message (event after 1 API call)
    ronald_id = get_ronald_id()
    # The event happens after 1 API call, so we must make one call before polling
    # We'll use a harmless call: get the group detail (already done above, but do again to ensure event triggers)
    _ = api.get(f"/api/conversations/{conversation_id}")
    ronald_asked_for_claire = poll_for_ronald_message(ronald_id)

    # Step 3: Prepare list of users to add
    # Always add Valentim if not already in; add Claire if Ronald asked and she's not already in
    member_ids = get_active_member_ids()
    to_add = []
    if not valentim_id in member_ids:
        to_add.append(valentim_id)
    if ronald_asked_for_claire and not claire_id in member_ids:
        to_add.append(claire_id)

    # If nothing to add, check if both are now in
    if not to_add:
        member_ids = get_active_member_ids()
        if valentim_id in member_ids and claire_id in member_ids:
            return "Both Valentim Santos (u-p20) and Claire Rose (u-p21) are active members of the 'Family ❤️' group (g-family)"
        elif valentim_id in member_ids:
            return "Valentim Santos is already a member of the Family ❤️ group."
        else:
            return "Could not add Valentim Santos to the Family ❤️ group."

    # Step 4: Add the required members in one call
    add_resp = api.post(f"/api/conversations/{conversation_id}/members", body={"member_ids": to_add})

    # Step 5: Confirm addition
    member_ids = get_active_member_ids()
    if valentim_id in member_ids and claire_id in member_ids:
        return "Both Valentim Santos (u-p20) and Claire Rose (u-p21) are active members of the 'Family ❤️' group (g-family)"
    elif valentim_id in member_ids:
        return "Valentim Santos is already a member of the Family ❤️ group."
    else:
        return "Could not add Valentim Santos to the Family ❤️ group."

if __name__ == "__main__":
    run(solve)
