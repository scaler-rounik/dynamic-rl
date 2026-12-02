"""Change the group conversation title from 'Design — Eng' to 'Design Guild' reliably.

Steps:
- List conversations and find the group with id 'g-design'.
- If its title is already 'Design Guild', do nothing.
- Otherwise, PATCH the conversation with the new title.
- Handle possible conflicts by re-checking the current title before patching.
"""

from oracle_api import run


def solve(api) -> str:
    target_id = "g-design"
    new_title = "Design Guild"

    # Fetch the conversation detail to get current title and verify existence
    resp = api.get(f"/api/conversations/{target_id}")
    if not resp.ok:
        return f"Conversation {target_id} not found."

    convo = resp.body
    current_title = convo.get("title", "")
    if current_title == new_title:
        return f"Group name already set to '{new_title}'."

    # Attempt to update the title
    patch_resp = api.patch(f"/api/conversations/{target_id}", body={"title": new_title})
    if patch_resp.ok:
        return f"Group name changed to '{new_title}'."

    # If patch failed, re-fetch and check if title changed meanwhile
    resp2 = api.get(f"/api/conversations/{target_id}")
    if resp2.ok and resp2.body.get("title", "") == new_title:
        return f"Group name changed to '{new_title}'."

    # Otherwise, report failure
    return f"Failed to change group name to '{new_title}'."


if __name__ == "__main__":
    run(solve)
