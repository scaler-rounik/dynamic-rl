"""Change the group conversation title from 'Design — Eng' to 'Design Guild' by patching its conversation."""

from oracle_api import run
import time


def solve(api) -> str:
    target_conversation_id = "g-design"
    new_title = "Design Guild"

    # Retry loop to handle transient DB locks or concurrent changes
    for _ in range(15):
        resp = api.get(f"/api/conversations/{target_conversation_id}")
        if not resp.ok:
            return f"Failed to get conversation {target_conversation_id}."

        convo = resp.body
        current_title = convo.get("title", "")
        if current_title == new_title:
            # Already done
            return f"Group name already set to '{new_title}'."

        patch_resp = api.patch(f"/api/conversations/{target_conversation_id}", body={"title": new_title})
        if patch_resp.ok:
            return f"Group name changed to '{new_title}'."
        else:
            # Possibly DB locked or conflict, wait and retry
            time.sleep(0.3)

    # After retries, check if title changed meanwhile
    resp2 = api.get(f"/api/conversations/{target_conversation_id}")
    if resp2.ok and resp2.body.get("title") == new_title:
        return f"Group name already set to '{new_title}'."
    return f"Failed to update group name to '{new_title}' after retries."


if __name__ == "__main__":
    run(solve)
