from oracle_api import run
import time

def solve(api) -> str:
    """
    Wait for Clodomiro Santos to send the exact message "ok this is genuinely great, thanks for sending"
    in the WhatsApp group chat, then forward that message to the conversation with Sofia Hayes.
    If already forwarded (with correct forwarded_from_message_id), do nothing. Handles dynamic arrival of the message.
    """
    TARGET_BODY = "ok this is genuinely great, thanks for sending"
    WHATSAPP_GROUP_ID = "g-whatsapp"
    WHATSAPP_AUTHOR_ID = "u-p23"  # Clodomiro Santos
    TARGET_CONVO_ID = "convo-u-p02"  # Sofia Hayes
    CURRENT_USER_ID = "me-0001"

    def normalize(text):
        if text is None:
            return ""
        return " ".join(str(text).split()).casefold()

    # Step 1: Wait for the WhatsApp group message from Clodomiro Santos to arrive (by normalized body)
    # The event happens after the first API call, so we must call once before polling for the message.
    _ = api.get(f"/api/conversations/{WHATSAPP_GROUP_ID}/messages")
    whatsapp_msg_id = None
    for attempt in range(25):
        resp = api.get(f"/api/conversations/{WHATSAPP_GROUP_ID}/messages")
        if resp.ok:
            # Messages are in ascending order (oldest first), so newest is last
            for m in reversed(resp.body):
                if (
                    m.get("author_id") == WHATSAPP_AUTHOR_ID
                    and normalize(m.get("body")) == normalize(TARGET_BODY)
                ):
                    whatsapp_msg_id = m.get("id")
                    break
            if whatsapp_msg_id:
                break
        time.sleep(0.2)
    if not whatsapp_msg_id:
        return "Message from Clodomiro Santos not found in WhatsApp group."

    # Step 2: Check if already forwarded to Sofia Hayes (with correct forwarded_from_message_id and normalized body)
    for _ in range(3):
        resp = api.get(f"/api/conversations/{TARGET_CONVO_ID}/messages")
        if resp.ok:
            for m in resp.body:
                if (
                    m.get("author_id") == CURRENT_USER_ID
                    and m.get("is_forwarded")
                    and normalize(m.get("body")) == normalize(TARGET_BODY)
                    and m.get("forwarded_from_message_id") == whatsapp_msg_id
                ):
                    return "Message already forwarded to Sofia Hayes."
            break
        time.sleep(0.2)

    # Step 3: Forward the message to Sofia Hayes
    forward_resp = api.post(
        "/api/conversations/messages/forward",
        body={
            "message_ids": [whatsapp_msg_id],
            "conversation_ids": [TARGET_CONVO_ID],
        },
    )
    # Even if this fails, check if the message is already there (idempotency)
    # Step 4: Confirm the forwarded message appears in Sofia Hayes's chat
    for _ in range(10):
        resp = api.get(f"/api/conversations/{TARGET_CONVO_ID}/messages")
        if resp.ok:
            for m in resp.body:
                if (
                    m.get("author_id") == CURRENT_USER_ID
                    and m.get("is_forwarded")
                    and normalize(m.get("body")) == normalize(TARGET_BODY)
                    and m.get("forwarded_from_message_id") == whatsapp_msg_id
                ):
                    return "Message forwarded successfully to Sofia Hayes."
        time.sleep(0.2)

    return "Forwarded message not found after forwarding attempt."

if __name__ == "__main__":
    run(solve)
