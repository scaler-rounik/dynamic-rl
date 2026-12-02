"""Event-reactive grader for the 'React to a message' feature: emoji comes from Clodomiro's group message."""

from __future__ import annotations
from typing import Any, Dict
from grader.utils import run_evaluation_criteria

CURRENT_USER_ID = "me-0001"
TARGET_MESSAGE_ID = "convo-u-p01-0004"
GROUP_CONVO_ID = "g-whatsapp"
CLODOMIRO_ID = "u-p23"

# Helper: find the last emoji-only message from Clodomiro in the group chat
import re

def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def _find_clodomiro_emoji(state: Dict[str, Any]) -> str | None:
    messages = state.get("messages", []) or []
    # Find the last message in g-whatsapp from Clodomiro that is a single emoji (possibly with variation selector)
    for msg in reversed(messages):
        if (
            msg.get("conversation_id") == GROUP_CONVO_ID
            and msg.get("author_id") == CLODOMIRO_ID
            and isinstance(msg.get("body"), str)
        ):
            body = msg["body"].strip()
            # Accept a single emoji (with optional VS-16)
            if re.fullmatch(r"\X", body, re.UNICODE):
                return body
    return None

def eval_message_reacted_with_clodomiro_emoji(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    emoji = _find_clodomiro_emoji(state)
    if not emoji:
        return 0.0
    for r in state.get("reactions", []) or []:
        if (
            str(r.get("message_id")) == str(TARGET_MESSAGE_ID)
            and r.get("from_id") == CURRENT_USER_ID
            and r.get("emoji") == emoji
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
