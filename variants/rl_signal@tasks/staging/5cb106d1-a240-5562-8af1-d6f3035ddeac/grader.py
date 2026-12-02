"""Grader for the event-reactive 'Forward a message' variant: must forward the WhatsApp group message from Clodomiro Santos with the exact body into Sofia Hayes's chat."""

from __future__ import annotations
from typing import Any, Dict
from grader.utils import run_evaluation_criteria

CURRENT_USER_ID = "me-0001"
TARGET_CONVERSATION_ID = "convo-u-p02"
TARGET_BODY = "ok this is genuinely great, thanks for sending"
WHATSAPP_GROUP_ID = "g-whatsapp"
WHATSAPP_AUTHOR_ID = "u-p23"


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split()).casefold()

def _rows(state: Dict[str, Any], table: str) -> list:
    return state.get(table, []) or []

def eval_message_forwarded(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    target = _normalize_text(TARGET_BODY)
    # Find the WhatsApp group message from Clodomiro Santos with the exact body
    whatsapp_msg_id = None
    for m in _rows(state, "messages"):
        if (
            m.get("conversation_id") == WHATSAPP_GROUP_ID
            and m.get("author_id") == WHATSAPP_AUTHOR_ID
            and _normalize_text(m.get("body")) == target
        ):
            whatsapp_msg_id = m.get("id")
            break
    if not whatsapp_msg_id:
        return 0.0
    # Now, check if the current user forwarded THAT message into Sofia Hayes's chat
    for m in _rows(state, "messages"):
        if (
            m.get("conversation_id") == TARGET_CONVERSATION_ID
            and m.get("author_id") == CURRENT_USER_ID
            and m.get("is_forwarded")
            and _normalize_text(m.get("body")) == target
            and m.get("forwarded_from_message_id") == whatsapp_msg_id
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
