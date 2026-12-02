"""Grader for the event-reactive 'Create a poll' task: must use Claire's suggested options."""

from __future__ import annotations
import json
from typing import Any, Dict
from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "g-trip"
TARGET_QUESTION = "Which weekend works best?"
CLAIRE_AUTHOR_ID = "u-p21"
CLAIRE_OPTIONS = ["Friday to Sunday", "Saturday to Monday"]
CLAIRE_MESSAGE_BODY = "Let's do a poll: options could be 'Friday to Sunday' and 'Saturday to Monday'!"


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().lower()

def _json_load(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    if not value:
        return None
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return None

def eval_poll_created_with_claire_options(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    # Find Claire's message with the options
    claire_msg_found = False
    for m in state.get("messages", []) or []:
        if (
            m.get("conversation_id") == TARGET_CONVERSATION_ID
            and m.get("author_id") == CLAIRE_AUTHOR_ID
            and _normalize_text(m.get("body")) == _normalize_text(CLAIRE_MESSAGE_BODY)
        ):
            claire_msg_found = True
            break
    if not claire_msg_found:
        return 0.0
    # Now check for the poll
    for m in state.get("messages", []) or []:
        if m.get("conversation_id") == TARGET_CONVERSATION_ID and m.get("poll"):
            poll = _json_load(m.get("poll"))
            if not isinstance(poll, dict):
                continue
            if _normalize_text(poll.get("question")) != _normalize_text(TARGET_QUESTION):
                continue
            options = poll.get("options")
            if not isinstance(options, list):
                continue
            # Must match Claire's options exactly (order and text)
            if [o.strip() for o in options] == CLAIRE_OPTIONS:
                return 1.0
    return 0.0

def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )

__all__ = ["grader_fn"]
