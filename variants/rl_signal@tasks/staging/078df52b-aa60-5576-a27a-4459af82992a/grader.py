"""Grader for the event-reactive 'Send a text message' variant: must copy Clodomiro Santos's WhatsApp group message to Naomi Li."""

from __future__ import annotations
from typing import Any, Dict, List
from grader.utils import run_evaluation_criteria

CURRENT_USER_ID = "me-0001"
TARGET_CONVERSATION_ID = "convo-u-p01"
GROUP_AUTHOR_ID = "u-p23"
GROUP_CONVERSATION_ID = "g-whatsapp"

# The body to copy is the one Clodomiro Santos sends to the WhatsApp group in the event.
EVENT_BODY = "Running five minutes late, be right there"

def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split()).strip().lower()

def _rows(state: Dict[str, Any], table: str) -> List[Dict[str, Any]]:
    rows = state.get(table)
    return rows if isinstance(rows, list) else []

def eval_text_message_sent(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    target = _normalize_text(EVENT_BODY)
    for m in _rows(state, "messages"):
        if (
            m.get("conversation_id") == TARGET_CONVERSATION_ID
            and m.get("author_id") == CURRENT_USER_ID
            and m.get("type") == "outgoing"
            and not m.get("deleted_for_everyone")
            and not m.get("system_event")
            and _normalize_text(m.get("body")) == target
        ):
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
