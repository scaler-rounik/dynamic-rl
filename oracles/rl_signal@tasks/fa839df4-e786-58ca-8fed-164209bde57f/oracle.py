from oracle_api import run
import time

def solve(api) -> str:
    """
    Wait for Naomi Li's message asking to mute for one hour, then mute convo-u-p01 for exactly one hour.
    If already muted for about one hour, do nothing.
    Reactively fetch conversation state before patching to handle concurrent changes.
    """
    convo_id = "convo-u-p01"

    # Wait for Naomi Li's message event by polling messages in the conversation
    # We expect the event after the first call, so do one call first (get convo detail)
    resp = api.get(f"/api/conversations/{convo_id}")
    if not resp.ok:
        return "Conversation not found."
    # Poll messages up to ~25 tries or until a message from Naomi Li with the mute request appears
    # We identify Naomi Li's messages by sender name or id in messages? We'll check messages bodies for "mute for one hour"
    # Since instructions say Naomi Li will send a message asking to mute for one hour, we look for that text in messages.
    found_request = False
    tries = 0
    while tries < 25 and not found_request:
        msgs_resp = api.get(f"/api/conversations/{convo_id}/messages")
        if not msgs_resp.ok:
            return "Failed to fetch messages."
        messages = msgs_resp.body
        for m in messages:
            # Check if message is from Naomi Li and contains mute request text
            # We know Naomi Li is the other party in convo-u-p01, so sender_id should be Naomi Li's user id
            # But we don't have Naomi Li's user id directly, so we check message body text for "mute for one hour"
            body = m.get("body", "").lower()
            if "mute" in body and "one hour" in body:
                found_request = True
                break
        if not found_request:
            tries += 1
            time.sleep(0.2)  # small delay to avoid hammering

    if not found_request:
        return "No mute request message from Naomi Li found."

    # Now fetch conversation detail to check mute status and expiration
    resp = api.get(f"/api/conversations/{convo_id}")
    if not resp.ok:
        return "Conversation not found."

    convo = resp.body
    is_muted = convo.get("is_muted")
    mute_expires_at = convo.get("mute_expires_at")

    now_ms = int(time.time() * 1000)
    one_hour_ms = 60 * 60 * 1000
    five_min_ms = 5 * 60 * 1000
    lower_bound = now_ms + one_hour_ms - five_min_ms
    upper_bound = now_ms + one_hour_ms + five_min_ms

    # If already muted and mute_expires_at is within 5 minutes of one hour from now, do nothing
    if is_muted and isinstance(mute_expires_at, (int, float)) and lower_bound <= mute_expires_at <= upper_bound:
        return "Conversation is already muted for one hour."

    # Otherwise, patch conversation to mute for one hour from now
    patch_body = {
        "is_muted": True,
        "mute_expires_at": now_ms + one_hour_ms
    }
    patch_resp = api.patch(f"/api/conversations/{convo_id}", body=patch_body)
    if not patch_resp.ok:
        # Possibly concurrent change, re-check if muted now for one hour
        resp2 = api.get(f"/api/conversations/{convo_id}")
        if resp2.ok:
            convo2 = resp2.body
            is_muted2 = convo2.get("is_muted")
            mute_expires_at2 = convo2.get("mute_expires_at")
            if is_muted2 and isinstance(mute_expires_at2, (int, float)) and lower_bound <= mute_expires_at2 <= upper_bound:
                return "Conversation is already muted for one hour."
        return "Failed to mute the conversation for one hour."

    return "Conversation muted for one hour."

if __name__ == "__main__":
    run(solve)
