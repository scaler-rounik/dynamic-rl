from oracle_api import run


def solve(api) -> str:
    """
    Mark the conversation with 'Sofia Hayes' (id 'convo-u-p02') as unread.
    The conversation is currently read (marked_unread = false).
    We PATCH the conversation with marked_unread = true.
    If already marked unread, do nothing.
    """

    convo_id = "convo-u-p02"

    # Get conversation detail to check current marked_unread state
    resp = api.get(f"/api/conversations/{convo_id}")
    if not resp.ok:
        return f"Failed to get conversation {convo_id}"

    convo = resp.body
    if convo.get("marked_unread"):
        # Already marked unread, nothing to do
        return "Conversation already marked as unread"

    # Mark as unread by patching marked_unread = true
    patch_resp = api.patch(f"/api/conversations/{convo_id}", body={"marked_unread": True})
    if not patch_resp.ok:
        # Possibly conflict or not found, re-check state once
        resp2 = api.get(f"/api/conversations/{convo_id}")
        if resp2.ok and resp2.body.get("marked_unread"):
            return "Conversation marked as unread after retry"
        return f"Failed to mark conversation as unread: {patch_resp.status}"

    return "Conversation marked as unread"


if __name__ == "__main__":
    run(solve)
