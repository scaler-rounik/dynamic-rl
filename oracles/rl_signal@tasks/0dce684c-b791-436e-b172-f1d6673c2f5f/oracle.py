"""React with a red heart to Naomi Li's message 'Absolutely. 1pm at the usual place?'.

The message id is known: convo-u-p01-0004.
We check if the current user (me-0001) already reacted with the red heart (❤️).
If not, we post the reaction via the API.
"""

from oracle_api import run

TARGET_MESSAGE_ID = "convo-u-p01-0004"
TARGET_EMOJI = "\u2764\ufe0f"  # red heart
CURRENT_USER_ID = "me-0001"


def solve(api) -> str:
    # Get reactions on the target message to check if reaction already exists
    resp = api.get(f"/api/conversations/convo-u-p01/messages/{TARGET_MESSAGE_ID}/react")
    # The endpoint for getting reactions on a message is not listed, so fallback:
    # Instead, get the conversation messages with reactions included
    # The conversation id is "convo-u-p01"
    conv_id = "convo-u-p01"
    resp = api.get(f"/api/conversations/{conv_id}/messages")
    if not resp.ok:
        return "Failed to fetch messages."
    messages = resp.body or []
    # Find the target message
    target_msg = None
    for m in messages:
        if m.get("id") == TARGET_MESSAGE_ID:
            target_msg = m
            break
    if target_msg is None:
        return "Target message not found."
    # Check if current user reacted with the target emoji
    reactions = target_msg.get("reactions") or []
    for r in reactions:
        if r.get("from_id") == CURRENT_USER_ID and r.get("emoji") == TARGET_EMOJI:
            # Already reacted correctly
            return "Already reacted with red heart."
    # Not reacted yet, post reaction
    post_resp = api.post(f"/api/conversations/{conv_id}/messages/{TARGET_MESSAGE_ID}/react", body={"emoji": TARGET_EMOJI})
    if post_resp.ok:
        return "Reacted with red heart."
    # If failed, maybe reaction already exists or conflict, re-check reactions once more
    resp2 = api.get(f"/api/conversations/{conv_id}/messages")
    if not resp2.ok:
        return "Failed to fetch messages after reaction attempt."
    messages2 = resp2.body or []
    for m in messages2:
        if m.get("id") == TARGET_MESSAGE_ID:
            reactions2 = m.get("reactions") or []
            for r in reactions2:
                if r.get("from_id") == CURRENT_USER_ID and r.get("emoji") == TARGET_EMOJI:
                    return "Already reacted with red heart."
            break
    return "Failed to react with red heart."


if __name__ == "__main__":
    run(solve)
