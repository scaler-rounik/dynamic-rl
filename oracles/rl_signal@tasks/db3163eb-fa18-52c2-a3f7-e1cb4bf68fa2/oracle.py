"""Set the group description of 'Design — Eng' to exactly the text Emily Mitchell sent in that group chat.

Reactive approach:
- Fetch the group conversation detail.
- Fetch messages in the group until a message from Emily Mitchell appears.
- If the group's description already matches Emily's message, do nothing.
- Otherwise, PATCH the conversation with the new description.
- Confirm success by re-fetching and checking the description.
- If the conversation or message disappears or PATCH fails, retry or report failure.
"""

from oracle_api import run

TARGET_CONVERSATION_ID = "g-design"
EMILY_ID = "u-p18"


def fetch_emily_message(api) -> str | None:
    # Poll messages in the group until we find a message from Emily Mitchell with a string body.
    # Retry up to ~25 times to handle event arrival.
    for _ in range(25):
        resp = api.get(f"/api/conversations/{TARGET_CONVERSATION_ID}/messages")
        if not resp.ok:
            return None
        msgs = resp.body
        for m in msgs:
            if m.get("author_id") == EMILY_ID and isinstance(m.get("body"), str):
                return m["body"]
        # Wait a bit by making another call (time advances with calls)
    return None


def solve(api) -> str:
    # Fetch conversation detail
    resp = api.get(f"/api/conversations/{TARGET_CONVERSATION_ID}")
    if not resp.ok:
        return f"Failed to fetch conversation {TARGET_CONVERSATION_ID}."

    convo = resp.body
    current_desc = convo.get("description")

    # Fetch Emily's message text (polling for event)
    emily_text = fetch_emily_message(api)
    if emily_text is None:
        return "Emily's message with the new description not found."

    # If description already matches Emily's message, do nothing
    if current_desc == emily_text:
        return "Group description already set to the target text."

    # Patch the conversation with the new description
    patch_resp = api.patch(f"/api/conversations/{TARGET_CONVERSATION_ID}", body={"description": emily_text})
    if not patch_resp.ok:
        # Possibly conversation changed or was deleted, try to refetch once more
        resp2 = api.get(f"/api/conversations/{TARGET_CONVERSATION_ID}")
        if not resp2.ok:
            return f"Failed to update description: conversation {TARGET_CONVERSATION_ID} not found."
        if resp2.body.get("description") == emily_text:
            return "Group description already set to the target text."
        return f"Failed to update description for conversation {TARGET_CONVERSATION_ID}."

    # Confirm the update by refetching
    confirm_resp = api.get(f"/api/conversations/{TARGET_CONVERSATION_ID}")
    if not confirm_resp.ok:
        return f"Failed to confirm updated description for conversation {TARGET_CONVERSATION_ID}."
    if confirm_resp.body.get("description") != emily_text:
        return f"Description update did not persist for conversation {TARGET_CONVERSATION_ID}."

    return "Group description updated successfully."


if __name__ == "__main__":
    run(solve)
