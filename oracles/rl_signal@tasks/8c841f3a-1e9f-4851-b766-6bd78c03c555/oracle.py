"""Set the disappearing messages timer to 1 week for the conversation with Sofia Hayes.

The conversation ID is known (convo-u-p02). We fetch its current state,
check if the expiration_seconds is already 604800 (1 week). If not, we PATCH
the conversation to set expiration_seconds to 604800. We handle possible
conflicts by re-fetching and retrying once. If the conversation disappears,
we return a failure message.
"""

from oracle_api import run


def solve(api) -> str:
    target_convo_id = "convo-u-p02"
    target_expiration = 604800  # 1 week in seconds

    # Fetch the conversation detail to check current expiration_seconds
    resp = api.get(f"/api/conversations/{target_convo_id}")
    if not resp.ok:
        return f"Failed to fetch conversation {target_convo_id}."

    convo = resp.body
    current_exp = convo.get("expiration_seconds", 0)
    if current_exp == target_expiration:
        # Already set correctly
        return "Disappearing messages timer is already set to 1 week."

    # Try to patch the expiration_seconds to 604800
    patch_body = {"expiration_seconds": target_expiration}
    resp_patch = api.patch(f"/api/conversations/{target_convo_id}", body=patch_body)
    if resp_patch.ok:
        return "Disappearing messages timer set to 1 week."

    # If patch failed, re-fetch and check if someone else set it meanwhile
    resp2 = api.get(f"/api/conversations/{target_convo_id}")
    if not resp2.ok:
        return f"Failed to fetch conversation {target_convo_id} after patch failure."

    convo2 = resp2.body
    if convo2.get("expiration_seconds", 0) == target_expiration:
        return "Disappearing messages timer set to 1 week."

    # Otherwise, patch failed and timer not set, return failure
    return "Failed to set disappearing messages timer to 1 week."


if __name__ == "__main__":
    run(solve)
