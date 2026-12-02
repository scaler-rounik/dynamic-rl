"""Open chat convo-u-p04 with Deeksha Mendonsa and block it if not already blocked."""

from oracle_api import run


def solve(api) -> str:
    convo_id = "convo-u-p04"

    # Fetch the conversation detail to check current block status
    resp = api.get(f"/api/conversations/{convo_id}")
    if not resp.ok:
        return f"Failed to fetch conversation {convo_id}."

    convo = resp.body
    if convo.get("is_blocked"):
        # Already blocked, nothing to do
        return "Conversation with Deeksha Mendonsa is already blocked."

    # Patch the conversation to set is_blocked = True
    patch_resp = api.patch(f"/api/conversations/{convo_id}", body={"is_blocked": True})
    if not patch_resp.ok:
        # Possibly the conversation changed, re-check once
        resp2 = api.get(f"/api/conversations/{convo_id}")
        if resp2.ok and resp2.body.get("is_blocked"):
            return "Conversation with Deeksha Mendonsa is already blocked."
        return f"Failed to block conversation {convo_id}."

    # Confirm the block succeeded by fetching again
    confirm_resp = api.get(f"/api/conversations/{convo_id}")
    if confirm_resp.ok and confirm_resp.body.get("is_blocked"):
        return "Conversation with Deeksha Mendonsa is now blocked."
    else:
        return "Failed to confirm blocking the conversation."


if __name__ == "__main__":
    run(solve)
