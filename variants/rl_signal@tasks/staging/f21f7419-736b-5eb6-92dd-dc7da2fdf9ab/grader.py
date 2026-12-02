"""Grader for: Set the disappearing-messages timer to the value Sofia requests in her message."""

from __future__ import annotations
from typing import Any, Dict, List, Optional
import re
from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "convo-u-p02"
SOFIA_USER_ID = "u-p02"

# Map common timer phrases to seconds
TIMER_PRESETS = {
    "off": 0,
    "30 seconds": 30,
    "5 minutes": 300,
    "1 hour": 3600,
    "8 hours": 28800,
    "1 day": 86400,
    "1 week": 604800,
    "4 weeks": 2419200,
}

# Acceptable phrasings for each preset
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

def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def _find_by_id(rows: List[Dict[str, Any]], target_id: str) -> Optional[Dict[str, Any]]:
    if not isinstance(rows, list):
        return None
    for row in rows:
        if isinstance(row, dict) and str(row.get("id")) == str(target_id):
            return row
    return None

def _find_sofia_timer_request(messages: List[Dict[str, Any]]) -> Optional[int]:
    # Find the latest message from Sofia in the target conversation that requests a timer
    for msg in reversed(messages):
        if (
            msg.get("conversation_id") == TARGET_CONVERSATION_ID
            and msg.get("author_id") == SOFIA_USER_ID
            and isinstance(msg.get("body"), str)
        ):
            body = msg["body"].strip().lower()
            # Try to match a preset
            for pat, seconds in PRESET_PATTERNS:
                if pat.search(body):
                    return seconds
            # Try to extract a custom time in minutes/hours/seconds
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

def eval_disappearing_timer_matches_sofia_request(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    convo = _find_by_id(state.get("conversations", []), TARGET_CONVERSATION_ID)
    if not convo:
        return 0.0
    messages = state.get("messages", [])
    requested = _find_sofia_timer_request(messages)
    if requested is None:
        return 0.0
    try:
        return 1.0 if int(convo.get("expiration_seconds") or 0) == requested else 0.0
    except (TypeError, ValueError):
        return 0.0

def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )

__all__ = ["grader_fn"]
