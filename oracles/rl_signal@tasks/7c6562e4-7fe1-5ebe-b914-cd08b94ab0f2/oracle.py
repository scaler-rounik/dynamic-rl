from oracle_api import run


def solve(api) -> str:
    """
    Mute notifications for the conversation with Naomi Li (id 'convo-u-p01').
    If already muted, do nothing. Otherwise, patch the conversation to set is_muted=True.
    Reactively fetch the conversation state before patching to handle concurrent changes.
    """
    convo_id = "convo-u-p01"

    # Fetch the conversation detail to check current mute status
    resp = api.get(f"/api/conversations/{convo_id}")
    if not resp.ok:
        return "Conversation not found."

    convo = resp.body
    if convo.get("is_muted"):
        # Already muted, nothing to do
        return "Conversation is already muted."

    # Patch the conversation to mute it permanently (no expiration)
    patch_resp = api.patch(f"/api/conversations/{convo_id}", body={"is_muted": True, "mute_expires_at": None})
    if not patch_resp.ok:
        # Possibly concurrent change, re-check if muted now
        resp2 = api.get(f"/api/conversations/{convo_id}")
        if resp2.ok and resp2.body.get("is_muted"):
            return "Conversation is already muted."
        return "Failed to mute the conversation."

    return "Conversation muted."


if __name__ == "__main__":
    run(solve)
