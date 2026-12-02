"""Open the chat with Naomi Li. Wait for her new message requesting to pin her last message, then pin the most recent message she sent (the one she refers to as her last message) AFTER her request."""

from oracle_api import run
import time

NAOMI_ID = "u-p01"
CONVO_ID = "convo-u-p01"

def get_messages(api, limit=100):
    resp = api.get(f"/api/conversations/{CONVO_ID}/messages", query={"limit": limit})
    if not resp.ok:
        return []
    return resp.body or []

def find_naomi_pin_request(messages, after_timestamp):
    """Find Naomi's message asking to pin her last message, sent after after_timestamp."""
    # Find the earliest message from Naomi after after_timestamp that asks to pin her last message
    for m in messages:
        if (
            m.get("author_id") == NAOMI_ID
            and m.get("timestamp", 0) > after_timestamp
            and "pin" in (m.get("body") or "").lower()
            and "last message" in (m.get("body") or "").lower()
        ):
            return m
    return None

def find_latest_naomi_message(messages, before_timestamp=None):
    """Find the latest message from Naomi Li (by timestamp, highest), optionally before a timestamp."""
    naomi_msgs = [m for m in messages if m.get("author_id") == NAOMI_ID]
    if before_timestamp is not None:
        naomi_msgs = [m for m in naomi_msgs if m.get("timestamp", 0) < before_timestamp]
    if not naomi_msgs:
        return None
    naomi_msgs.sort(key=lambda m: m.get("timestamp", 0), reverse=True)
    return naomi_msgs[0]

def solve(api) -> str:
    # 1. Confirm the conversation exists
    resp = api.get(f"/api/conversations/{CONVO_ID}")
    if not resp.ok:
        return "Conversation with Naomi Li not found."

    # 2. Get current messages and note the latest timestamp
    messages = get_messages(api)
    if not messages:
        last_ts = 0
    else:
        last_ts = max(m.get("timestamp", 0) for m in messages)

    # 3. Wait for Naomi's new message requesting to pin her last message
    pin_request_msg = None
    for _ in range(25):
        time.sleep(0.2)
        messages = get_messages(api)
        pin_request_msg = find_naomi_pin_request(messages, after_timestamp=last_ts)
        if pin_request_msg:
            break
    if not pin_request_msg:
        return "Did not receive Naomi's pin request message."

    # 4. After her request, pin the most recent message from Naomi Li (her "last message" at the time of her request)
    # Find the latest Naomi message strictly before the pin request's timestamp
    target_msg = find_latest_naomi_message(messages, before_timestamp=pin_request_msg.get("timestamp", 0))
    if not target_msg:
        return "No message from Naomi Li found to pin before her request."

    # If already pinned, do nothing
    if target_msg.get("is_pinned"):
        return "Naomi Li's latest message before her request is already pinned."

    # Try to pin, retry if needed
    for _ in range(5):
        pin_resp = api.post(
            f"/api/conversations/{CONVO_ID}/messages/{target_msg['id']}/pin",
            body={"pinned": True, "replace_oldest": False},
        )
        if pin_resp.ok:
            return "Pinned Naomi Li's latest message before her request in the conversation."
        # If failed, check if it was pinned by someone else
        time.sleep(0.2)
        messages = get_messages(api)
        refreshed = find_latest_naomi_message(messages, before_timestamp=pin_request_msg.get("timestamp", 0))
        if refreshed and refreshed.get("is_pinned"):
            return "Naomi Li's latest message before her request was pinned by another process."
    # Final check if it's pinned
    messages = get_messages(api)
    refreshed = find_latest_naomi_message(messages, before_timestamp=pin_request_msg.get("timestamp", 0))
    if refreshed and refreshed.get("is_pinned"):
        return "Naomi Li's latest message before her request was pinned by another process."
    return "Failed to pin Naomi Li's latest message before her request."

if __name__ == "__main__":
    run(solve)
