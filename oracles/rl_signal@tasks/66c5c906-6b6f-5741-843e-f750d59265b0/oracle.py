from oracle_api import run

def solve(api):
    """
    Wait for Clodomiro Santos to send a message to the WhatsApp group chat,
    then copy the exact text of his message and send it as a new message to Naomi Li
    in the direct chat (conversation id 'convo-u-p01').
    If the message is already sent, do nothing.
    """
    import time

    GROUP_CONVO_ID = "g-whatsapp"
    GROUP_AUTHOR_ID = "u-p23"  # Clodomiro Santos
    TARGET_CONVO_ID = "convo-u-p01"
    CURRENT_USER_ID = "me-0001"

    def get_latest_clodomiro_group_message():
        """
        Returns (body, message_id, timestamp) of the latest non-deleted, non-system message
        from Clodomiro Santos in the WhatsApp group, or (None, None, None) if not found.
        """
        resp = api.get(f"/api/conversations/{GROUP_CONVO_ID}/messages")
        if not resp.ok:
            return None, None, None
        messages = resp.body
        filtered = [
            m for m in messages
            if m.get("author_id") == GROUP_AUTHOR_ID
            and not m.get("deleted_for_everyone")
            and not m.get("system_event")
        ]
        if not filtered:
            return None, None, None
        # Sort by timestamp descending
        filtered.sort(key=lambda m: m.get("timestamp", 0), reverse=True)
        msg = filtered[0]
        return msg.get("body"), msg.get("id"), msg.get("timestamp", 0)

    def already_sent_to_naomi(body):
        """
        Returns True if a message with the given body has already been sent by the current user
        to Naomi Li (convo-u-p01), and is not deleted or a system event.
        """
        resp = api.get(f"/api/conversations/{TARGET_CONVO_ID}/messages")
        if not resp.ok:
            return False
        for m in resp.body:
            if (
                m.get("conversation_id") == TARGET_CONVO_ID
                and m.get("author_id") == CURRENT_USER_ID
                and m.get("type") == "outgoing"
                and not m.get("deleted_for_everyone")
                and not m.get("system_event")
                and m.get("body") == body
            ):
                return True
        return False

    # 1. Make an initial call to start the event timer
    api.get("/api/contacts")  # harmless, triggers after_calls=1 event

    # 2. Wait for Clodomiro's message to appear in the WhatsApp group
    max_tries = 25
    for _ in range(max_tries):
        body, msg_id, ts = get_latest_clodomiro_group_message()
        if body is not None:
            break
        time.sleep(0.2)
    else:
        return "Clodomiro's message did not appear in the WhatsApp group."

    # 3. Check if already sent to Naomi
    if already_sent_to_naomi(body):
        return "Message already sent."

    # 4. Send the message to Naomi Li
    send_resp = api.post(f"/api/conversations/{TARGET_CONVO_ID}/messages", body={"body": body})
    if not send_resp.ok:
        # Retry in case the slot was taken by another process, or try again if the message just appeared
        # (could be a race with another agent)
        if already_sent_to_naomi(body):
            return "Message already sent."
        return "Failed to send the message."

    return "Message sent."

if __name__ == "__main__":
    run(solve)
