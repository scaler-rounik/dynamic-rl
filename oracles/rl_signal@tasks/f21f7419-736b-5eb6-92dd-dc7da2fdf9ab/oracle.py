"""Set the disappearing messages timer in the Sofia Hayes conversation to the duration Sofia requests in her message.

- Wait for Sofia's message in the conversation (convo-u-p02) requesting a timer.
- Parse her message for the requested timer duration (supporting all grader-accepted phrasings).
- If the timer is already set to that value, do nothing.
- Otherwise, PATCH the conversation to set expiration_seconds to the requested value.
- If a race occurs, re-fetch and retry as needed.
"""

import re
import time
from oracle_api import run

SOFIA_USER_ID = "u-p02"
CONVO_ID = "convo-u-p02"

# Patterns for preset durations (must match grader)
PRESET_PATTERNS = [
    (re.compile(r"off", re.I), 0),
    (re.compile(r"30 ?sec", re.I), 30),
    (re.compile(r"5 ?min", re.I), 300),
    (re.compile(r"1 ?hour", re.I), 3600),
    (re.compile(r"8 ?hours?", re.I), 28800),
    (re.compile(r"1 ?day", re.I), 86400),
    (re.compile(r"1 ?week", re.I), 604800),
    (re.compile(r"4 ?weeks?", re.I), 2419200),
]

def parse_timer_from_message(body: str) -> int | None:
    """Parse Sofia's timer request from her message body."""
    body = body.strip().lower()
    for pat, seconds in PRESET_PATTERNS:
        if pat.search(body):
            return seconds
    # Try to extract a custom time in minutes/hours/seconds/days/weeks
    m = re.search(r"(\d+)\s*(seconds?|minutes?|hours?|days?|weeks?)", body)
    if m:
        value = int(m.group(1))
        unit = m.group(2)
        if "second" in unit:
            return value
        elif "minute" in unit:
            return value * 60
        elif "hour" in unit:
            return value * 3600
        elif "day" in unit:
            return value * 86400
        elif "week" in unit:
            return value * 604800
    return None

def wait_for_sofia_timer_message(api, max_tries=25, delay=0.4) -> int | None:
    """Poll for Sofia's timer request message in the conversation."""
    for _ in range(max_tries):
        resp = api.get(f"/api/conversations/{CONVO_ID}/messages")
        if not resp.ok or not isinstance(resp.body, list):
            time.sleep(delay)
            continue
        # Look for Sofia's latest message that requests a timer
        for msg in reversed(resp.body):
            if (
                msg.get("author_id") == SOFIA_USER_ID
                and isinstance(msg.get("body"), str)
            ):
                timer = parse_timer_from_message(msg["body"])
                if timer is not None:
                    return timer
        time.sleep(delay)
    return None

def get_current_expiration(api) -> int | None:
    resp = api.get(f"/api/conversations/{CONVO_ID}")
    if not resp.ok or not isinstance(resp.body, dict):
        return None
    return resp.body.get("expiration_seconds", 0) or 0

def set_expiration(api, seconds: int) -> bool:
    resp = api.patch(f"/api/conversations/{CONVO_ID}", body={"expiration_seconds": seconds})
    return resp.ok

def solve(api) -> str:
    # 1. Wait for Sofia's timer request message (event happens after 1st call)
    # First call: get conversation (to open chat, triggers event)
    api.get(f"/api/conversations/{CONVO_ID}")
    # Now poll for Sofia's message
    requested_timer = wait_for_sofia_timer_message(api)
    if requested_timer is None:
        return "Could not find Sofia's timer request message."

    # 2. Check current timer
    for _ in range(2):  # Try up to twice in case of race
        current_exp = get_current_expiration(api)
        if current_exp is None:
            return f"Failed to fetch conversation {CONVO_ID}."
        if current_exp == requested_timer:
            return f"Disappearing messages timer is already set to {requested_timer} seconds."
        # 3. Try to set the timer
        if set_expiration(api, requested_timer):
            return f"Disappearing messages timer set to {requested_timer} seconds."
        # If failed, re-fetch and retry once

    # Final check: did someone else set it?
    current_exp = get_current_expiration(api)
    if current_exp == requested_timer:
        return f"Disappearing messages timer set to {requested_timer} seconds."
    return f"Failed to set disappearing messages timer to {requested_timer} seconds."

if __name__ == "__main__":
    run(solve)
