"""Open the chat with Naomi Li and pin the specified message."""

from oracle_api import run


def solve(api) -> str:
    convo_id = "convo-u-p01"
    msg_id = "convo-u-p01-0004"

    # Confirm the conversation exists and is accessible
    resp = api.get(f"/api/conversations/{convo_id}")
    if not resp.ok:
        return "Conversation with Naomi Li not found."

    # Get the message to check if it is already pinned
    resp = api.get(f"/api/conversations/{convo_id}/messages")
    if not resp.ok:
        return "Failed to fetch messages in the conversation."
    messages = resp.body or []
    target_msg = None
    for m in messages:
        if m.get("id") == msg_id:
            target_msg = m
            break
    if not target_msg:
        return "Target message not found in the conversation."

    # If already pinned, do nothing
    if target_msg.get("is_pinned"):
        return "Message already pinned."

    # Pin the message
    pin_resp = api.post(
        f"/api/conversations/{convo_id}/messages/{msg_id}/pin",
        body={"pinned": True, "replace_oldest": False},
    )
    if not pin_resp.ok:
        # Possibly the message was pinned by someone else meanwhile or replaced
        # Re-fetch messages and check again
        resp = api.get(f"/api/conversations/{convo_id}/messages")
        if not resp.ok:
            return "Failed to fetch messages after pin attempt."
        messages = resp.body or []
        for m in messages:
            if m.get("id") == msg_id and m.get("is_pinned"):
                return "Message pinned by another process."
        return "Failed to pin the message."

    return "Pinned the message 'Absolutely. 1pm at the usual place?' in Naomi Li conversation."


if __name__ == "__main__":
    run(solve)
