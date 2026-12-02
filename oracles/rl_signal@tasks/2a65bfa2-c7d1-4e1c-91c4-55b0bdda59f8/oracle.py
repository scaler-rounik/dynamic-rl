from oracle_api import run

def solve(api) -> str:
    """
    Open the chat with Naomi Li (conversation id 'convo-u-p01') and send the exact text message:
    "Running five minutes late, be right there".
    If the message is already sent, do nothing.
    """
    target_convo_id = "convo-u-p01"
    target_body = "Running five minutes late, be right there"

    # Check if the message is already sent by current user in that conversation
    resp = api.get(f"/api/conversations/{target_convo_id}/messages")
    if not resp.ok:
        return "Failed to fetch messages from Naomi Li conversation."

    messages = resp.body
    for m in messages:
        if (
            m.get("conversation_id") == target_convo_id
            and m.get("author_id") == "me-0001"
            and m.get("type") == "outgoing"
            and not m.get("deleted_for_everyone")
            and not m.get("system_event")
            and m.get("body") == target_body
        ):
            # Message already sent
            return "Message already sent."

    # Send the message
    send_resp = api.post(f"/api/conversations/{target_convo_id}/messages", body={"body": target_body})
    if not send_resp.ok:
        return "Failed to send the message."

    return "Message sent."

if __name__ == "__main__":
    run(solve)
