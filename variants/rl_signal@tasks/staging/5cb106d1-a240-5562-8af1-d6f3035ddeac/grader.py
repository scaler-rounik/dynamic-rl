"""Grader for the 'Forward a message' event-reactive variant: must forward the new message from Emily Mitchell in Design Guild to Sofia Hayes."""

from __future__ import annotations
from typing import Any, Dict
from grader.utils import run_evaluation_criteria

CURRENT_USER_ID = "me-0001"
TARGET_CONVERSATION_ID = "convo-u-p02"  # Sofia Hayes
TARGET_BODY = "ok this is genuinely great, thanks for sending"
EMILY_ID = "u-p18"
DESIGN_GUILD_ID = "g-design"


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
    # Find the message from Emily in Design Guild with the exact body
    emily_msg_id = None
    for m in _rows(state, "messages"):
        if (
            m.get("conversation_id") == DESIGN_GUILD_ID
            and m.get("author_id") == EMILY_ID
            and _normalize_text(m.get("body")) == target
        ):
            emily_msg_id = m.get("id")
            break
    if not emily_msg_id:
        return 0.0
    # Now check if the current user forwarded that message into Sofia's chat
    for m in _rows(state, "messages"):
        if (
            m.get("conversation_id") == TARGET_CONVERSATION_ID
            and m.get("author_id") == CURRENT_USER_ID
            and m.get("is_forwarded")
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
