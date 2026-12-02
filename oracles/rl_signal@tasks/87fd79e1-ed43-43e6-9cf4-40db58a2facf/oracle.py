"""Open the group chat 'Design — Eng' (id 'g-design') and set its description to the target text exactly.

Reactive approach:
- Fetch conversation detail to get current description.
- If description is already the target, do nothing.
- Otherwise PATCH the conversation with the new description.
- Confirm success by re-fetching and checking the description.
- If the conversation disappears or PATCH fails, report failure.
"""

from oracle_api import run


TARGET_CONVERSATION_ID = "g-design"
TARGET_DESCRIPTION = "Design + engineering sync for the mobile redesign"


def solve(api) -> str:
    # Fetch conversation detail to get current description
    resp = api.get(f"/api/conversations/{TARGET_CONVERSATION_ID}")
    if not resp.ok:
        return f"Failed to fetch conversation {TARGET_CONVERSATION_ID}."

    convo = resp.body
    current_desc = convo.get("description")
    if current_desc == TARGET_DESCRIPTION:
        return "Group description already set to the target text."

    # Patch the conversation with the target description
    patch_resp = api.patch(f"/api/conversations/{TARGET_CONVERSATION_ID}", body={"description": TARGET_DESCRIPTION})
    if not patch_resp.ok:
        # Possibly the conversation changed or was deleted, try to refetch once more
        resp2 = api.get(f"/api/conversations/{TARGET_CONVERSATION_ID}")
        if not resp2.ok:
            return f"Failed to update description: conversation {TARGET_CONVERSATION_ID} not found."
        if resp2.body.get("description") == TARGET_DESCRIPTION:
            return "Group description already set to the target text."
        return f"Failed to update description for conversation {TARGET_CONVERSATION_ID}."

    # Confirm the update by refetching
    confirm_resp = api.get(f"/api/conversations/{TARGET_CONVERSATION_ID}")
    if not confirm_resp.ok:
        return f"Failed to confirm updated description for conversation {TARGET_CONVERSATION_ID}."
    if confirm_resp.body.get("description") != TARGET_DESCRIPTION:
        return f"Description update did not persist for conversation {TARGET_CONVERSATION_ID}."

    return "Group description updated successfully."


if __name__ == "__main__":
    run(solve)
