from __future__ import annotations
from typing import Any, Dict
from grader.utils import run_evaluation_criteria

CURRENT_USER_ID = "me-0001"
TARGET_CONVERSATION_ID = "convo-u-p01"
TARGET_QUOTED_MESSAGE_ID = "convo-u-p01-0000"
GROUP_CONVERSATION_ID = "g-whatsapp"
CLODOMIRO_ID = "u-p23"
CLODOMIRO_BODY = "Good morning! Big day ahead \u2600\ufe0f"

def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def eval_reply_message_sent_with_clodomiro_text(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    # Find Clodomiro's message in the group chat
    clodomiro_msgs = [
        m for m in state.get("messages", []) or []
        if m.get("conversation_id") == GROUP_CONVERSATION_ID
        and m.get("author_id") == CLODOMIRO_ID
        and (m.get("body") or "").strip().lower() == CLODOMIRO_BODY.strip().lower()
    ]
    if not clodomiro_msgs:
        return 0.0
    # Now check for the reply in Naomi's chat with that body
    for m in state.get("messages", []) or []:
        if (
            m.get("conversation_id") == TARGET_CONVERSATION_ID
            and m.get("author_id") == CURRENT_USER_ID
            and str(m.get("quote_message_id")) == str(TARGET_QUOTED_MESSAGE_ID)
            and (m.get("body") or "").strip().lower() == CLODOMIRO_BODY.strip().lower()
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
