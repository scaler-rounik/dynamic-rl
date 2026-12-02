"""Wait for Clodomiro Santos's group message requesting a specific emoji reaction, then react to Naomi Li's lunch message with that emoji.

- Make an initial call to advance to after_calls=1 (event will happen after this).
- Poll the group chat (g-whatsapp) for a new message from Clodomiro Santos asking for a reaction, and extract the emoji from the message body.
- Check if the current user (me-0001) has already reacted to Naomi Li's message (convo-u-p01-0004) with that emoji.
- If not, react with the requested emoji.
- If already reacted, do nothing.
- If the reaction fails due to a race, re-check and retry if needed.
"""

from oracle_api import run
import re

TARGET_MESSAGE_ID = "convo-u-p01-0004"
CONV_ID = "convo-u-p01"
CURRENT_USER_ID = "me-0001"
GROUP_CONV_ID = "g-whatsapp"

def wait_for_clodomiro_emoji(api, max_tries=25):
    """
    Wait for Clodomiro Santos's message in the group chat that asks for a specific emoji.
    Returns the emoji string, or None if not found after max_tries.
    """
    seen_ids = set()
    for _ in range(max_tries):
        resp = api.get(f"/api/conversations/{GROUP_CONV_ID}/messages")
        if not resp.ok:
            continue
        messages = resp.body or []
        # Find the newest message from Clodomiro that asks for an emoji reaction
        for msg in reversed(messages):
            msg_id = msg.get("id")
            if msg_id in seen_ids:
                continue
            seen_ids.add(msg_id)
            author = msg.get("author_name") or ""
            if author != "Clodomiro Santos":
                continue
            body = msg.get("body")
            if not isinstance(body, str):
                continue
            # Try to extract the emoji: look for "put a <emoji> on" or "put a <emoji> reaction"
            m = re.search(r"put a ([^\s]+) (?:on|reaction)", body)
            if m:
                emoji = m.group(1)
                return emoji
        # Not found yet, try again (event may not have happened yet)
    return None

def get_target_message(api):
    """Fetch the target message object for Naomi Li's lunch message."""
    resp = api.get(f"/api/conversations/{CONV_ID}/messages")
    if not resp.ok:
        return None
    messages = resp.body or []
    for m in messages:
        if m.get("id") == TARGET_MESSAGE_ID:
            return m
    return None

def already_reacted(msg, emoji):
    """Check if CURRENT_USER_ID has already reacted to msg with emoji."""
    reactions = msg.get("reactions") or []
    for r in reactions:
        if r.get("from_id") == CURRENT_USER_ID and r.get("emoji") == emoji:
            return True
    return False

def solve(api) -> str:
    # 1. Make an initial call to advance to after_calls=1 (event will happen after this)
    _ = api.get(f"/api/conversations/{CONV_ID}/messages?limit=1")
    # 2. Wait for Clodomiro's message and extract the requested emoji
    emoji = wait_for_clodomiro_emoji(api)
    if not emoji:
        return "Did not receive Clodomiro's emoji request."
    # 3. Get the target message
    msg = get_target_message(api)
    if not msg:
        return "Target message not found."
    # 4. Check if already reacted
    if already_reacted(msg, emoji):
        return f"Already reacted with {emoji}."
    # 5. React with the requested emoji
    post_resp = api.post(f"/api/conversations/{CONV_ID}/messages/{TARGET_MESSAGE_ID}/react", body={"emoji": emoji})
    if post_resp.ok:
        return f"Reacted with {emoji}."
    # 6. If failed, re-fetch and check if reaction is now present (race)
    msg2 = get_target_message(api)
    if msg2 and already_reacted(msg2, emoji):
        return f"Already reacted with {emoji}."
    return f"Failed to react with {emoji}."

if __name__ == "__main__":
    run(solve)
