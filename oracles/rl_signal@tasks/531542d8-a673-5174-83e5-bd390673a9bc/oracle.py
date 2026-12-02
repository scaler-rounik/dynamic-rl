"""Mark the direct conversation with 'Naomi Li' (id 'convo-u-p01') as read.

The conversation initially has unread messages (unread_count > 0).
We call the dedicated endpoint to mark it read, then verify success.
If already marked read, do nothing.
"""

from oracle_api import run


def solve(api) -> str:
    convo_id = "convo-u-p01"

    # Fetch the conversation to check unread_count
    resp = api.get(f"/api/conversations/{convo_id}")
    if not resp.ok:
        return f"Failed to fetch conversation {convo_id}."

    convo = resp.body
    unread = convo.get("unread_count", 0)
    if unread == 0:
        # Already marked read
        return "Conversation already marked read."

    # Mark the conversation as read
    resp = api.post(f"/api/conversations/{convo_id}/read")
    if not resp.ok:
        # Possibly conversation disappeared or conflict, re-check
        resp2 = api.get(f"/api/conversations/{convo_id}")
        if resp2.ok and resp2.body.get("unread_count", 0) == 0:
            return "Conversation marked read."
        return f"Failed to mark conversation read: {resp.status}"

    # Confirm the unread_count is now zero
    resp = api.get(f"/api/conversations/{convo_id}")
    if resp.ok and resp.body.get("unread_count", 0) == 0:
        return "Conversation marked read."
    else:
        return "Failed to confirm conversation marked read."


if __name__ == "__main__":
    run(solve)
