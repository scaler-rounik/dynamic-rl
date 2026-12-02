from oracle_api import run


def solve(api) -> str:
    """
    Forward the exact message "ok this is genuinely great, thanks for sending"
    from the direct chat with Naomi Li (current page convo-u-p01) to the direct
    chat with Sofia Hayes (convo-u-p02) using the forward API endpoint.
    Reactively find the message by exact body match, then forward it.
    """

    TARGET_BODY = "ok this is genuinely great, thanks for sending"
    SOURCE_CONVO_ID = "convo-u-p01"  # Naomi Li conversation (from starting_page)
    TARGET_CONVO_ID = "convo-u-p02"  # Sofia Hayes conversation

    # Step 1: Check if the message is already forwarded in the target conversation
    # to avoid duplicate forwarding.
    messages_target = api.get(f"/api/conversations/{TARGET_CONVO_ID}/messages")
    if messages_target.ok:
        for m in messages_target.body:
            if (
                m.get("author_id") == "me-0001"
                and m.get("is_forwarded")
                and m.get("body") == TARGET_BODY
            ):
                # Already forwarded, done.
                return "Message already forwarded to Sofia Hayes."

    # Step 2: Find the message with exact body in the source conversation (Naomi Li)
    messages_source = api.get(f"/api/conversations/{SOURCE_CONVO_ID}/messages")
    if not messages_source.ok:
        return "Failed to load messages from Naomi Li conversation."

    # Find the message id with exact body match
    message_to_forward = None
    for m in messages_source.body:
        if m.get("body") == TARGET_BODY:
            message_to_forward = m
            break

    if not message_to_forward:
        return "Message to forward not found in Naomi Li conversation."

    message_id = message_to_forward["id"]

    # Step 3: Forward the message using the forward endpoint
    forward_resp = api.post(
        "/api/conversations/messages/forward",
        body={
            "message_ids": [message_id],
            "conversation_ids": [TARGET_CONVO_ID],
        },
    )
    if not forward_resp.ok:
        return "Failed to forward the message."

    # Step 4: Verify the forwarded message appears in the target conversation
    # with is_forwarded flag set and exact body.
    # Retry a few times in case of eventual consistency.
    for _ in range(10):
        messages_target = api.get(f"/api/conversations/{TARGET_CONVO_ID}/messages")
        if not messages_target.ok:
            continue
        for m in messages_target.body:
            if (
                m.get("author_id") == "me-0001"
                and m.get("is_forwarded")
                and m.get("body") == TARGET_BODY
            ):
                return "Message forwarded successfully to Sofia Hayes."
        # Wait a bit before retrying (simulate time passing)
        import time

        time.sleep(0.2)

    return "Forwarded message not found after forwarding attempt."


if __name__ == "__main__":
    run(solve)
