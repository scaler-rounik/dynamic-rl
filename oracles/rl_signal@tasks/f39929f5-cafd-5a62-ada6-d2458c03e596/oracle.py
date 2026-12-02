"""Archive the conversation with Benjamin Jones, but only after his new message arrives.

- Open the conversation (GET /api/conversations/{id}).
- Wait for the new message from Benjamin Jones to appear (poll /api/conversations/{id}/messages).
- Once the message is present, archive the conversation (PATCH /api/conversations/{id}, is_archived=True).
- Confirm the conversation is archived.
- Handles world changes and event timing robustly.
"""

from oracle_api import run
import time

def solve(api) -> str:
    target_convo_id = "convo-u-p05"
    benjamin_user_id = "u-p05"
    new_message_body = "Please don't archive this chat yet!"

    def message_arrived():
        msgs_resp = api.get(f"/api/conversations/{target_convo_id}/messages")
        if not msgs_resp.ok or not isinstance(msgs_resp.body, list):
            return False
        for msg in msgs_resp.body:
            # Defensive: skip if body is None
            body = msg.get("body")
            if (
                str(msg.get("author_id")) == benjamin_user_id
                and isinstance(body, str)
                and body.strip().lower() == new_message_body.strip().lower()
            ):
                return True
        return False

    # Step 1: Fetch the conversation to confirm it exists and get current state
    resp = api.get(f"/api/conversations/{target_convo_id}")
    if not resp.ok:
        return "Conversation with Benjamin Jones not found."

    # Step 2: Wait for the new message from Benjamin Jones to arrive
    # The event happens after the first API call (which we've just made)
    max_tries = 25
    for _ in range(max_tries):
        if message_arrived():
            break
        time.sleep(0.2)
    else:
        return "Benjamin Jones's new message did not arrive in time."

    # Step 3: Archive the conversation (if not already archived)
    # (Re-read in case world changed)
    for _ in range(2):
        convo_check = api.get(f"/api/conversations/{target_convo_id}")
        if not convo_check.ok:
            return "Conversation with Benjamin Jones not found."
        if convo_check.body.get("is_archived"):
            # Confirm the message is still present
            if message_arrived():
                return "Conversation with Benjamin Jones is already archived."
            else:
                # Should not happen, but be robust
                return "Conversation with Benjamin Jones is already archived, but message missing."
        patch_resp = api.patch(
            f"/api/conversations/{target_convo_id}",
            body={"is_archived": True}
        )
        if patch_resp.ok:
            break
        # If failed, try again after a short wait
        time.sleep(0.2)
    # Confirm archived and message present
    confirm = api.get(f"/api/conversations/{target_convo_id}")
    if confirm.ok and confirm.body.get("is_archived"):
        if message_arrived():
            return "Conversation with Benjamin Jones archived."
        else:
            return "Conversation with Benjamin Jones archived, but message missing."
    else:
        return "Failed to confirm archiving of the conversation with Benjamin Jones."

if __name__ == "__main__":
    run(solve)
