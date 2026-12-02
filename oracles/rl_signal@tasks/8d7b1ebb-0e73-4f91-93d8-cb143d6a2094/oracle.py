"""Archive the conversation with Benjamin Jones by patching its is_archived flag."""

from oracle_api import run


def solve(api) -> str:
    target_id = "convo-u-p05"

    # Fetch the conversation to confirm it exists and get current state
    resp = api.get(f"/api/conversations/{target_id}")
    if not resp.ok:
        return "Conversation with Benjamin Jones not found."

    convo = resp.body
    # If already archived, do nothing
    if convo.get("is_archived"):
        return "Conversation with Benjamin Jones is already archived."

    # Patch the conversation to set is_archived = True
    patch_resp = api.patch(f"/api/conversations/{target_id}", body={"is_archived": True})
    if not patch_resp.ok:
        # Possibly the conversation changed, re-check if archived now
        resp2 = api.get(f"/api/conversations/{target_id}")
        if resp2.ok and resp2.body.get("is_archived"):
            return "Conversation with Benjamin Jones is already archived."
        return "Failed to archive the conversation with Benjamin Jones."

    # Confirm archived
    confirm = api.get(f"/api/conversations/{target_id}")
    if confirm.ok and confirm.body.get("is_archived"):
        return "Conversation with Benjamin Jones archived."
    else:
        return "Failed to confirm archiving of the conversation with Benjamin Jones."


if __name__ == "__main__":
    run(solve)
