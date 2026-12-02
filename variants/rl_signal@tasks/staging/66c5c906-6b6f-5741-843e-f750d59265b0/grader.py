"""Grader for the event-reactive 'Send a text message' variant: must copy the WhatsApp group message from Clodomiro Santos to Naomi Li."""

from __future__ import annotations
from typing import Any, Dict, List
from grader.utils import run_evaluation_criteria

CURRENT_USER_ID = "me-0001"
TARGET_CONVERSATION_ID = "convo-u-p01"
GROUP_CONVERSATION_ID = "g-whatsapp"
GROUP_AUTHOR_ID = "u-p23"  # Clodomiro Santos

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

def _find_latest_group_message(state: Dict[str, Any]) -> str:
    # Find the latest message sent by Clodomiro Santos in the WhatsApp group
    group_msgs = [
        m for m in _rows(state, "messages")
        if m.get("conversation_id") == GROUP_CONVERSATION_ID
        and m.get("author_id") == GROUP_AUTHOR_ID
        and not m.get("deleted_for_everyone")
        and not m.get("system_event")
    ]
    if not group_msgs:
        return None
    # Use the latest by timestamp
    group_msgs.sort(key=lambda m: m.get("timestamp", 0), reverse=True)
    return group_msgs[0].get("body")

def eval_text_message_sent(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    group_body = _find_latest_group_message(state)
    if not group_body:
        return 0.0
    target = _normalize_text(group_body)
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
