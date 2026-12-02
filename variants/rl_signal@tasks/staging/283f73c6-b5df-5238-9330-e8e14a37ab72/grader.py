"""Grader for the event-reactive variant of "React to a message".

Validates that the current user has added the emoji requested by Emily Mitchell in the Design Guild group chat to Naomi Li's message.
"""

from __future__ import annotations
from typing import Any, Dict
from grader.utils import run_evaluation_criteria

CURRENT_USER_ID = "me-0001"
TARGET_MESSAGE_ID = "convo-u-p01-0004"
# The emoji Emily Mitchell requests in the event:
EMILY_REQUESTED_EMOJI = "🎉"


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def eval_message_reacted(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    for r in state.get("reactions", []) or []:
        if (
            str(r.get("message_id")) == str(TARGET_MESSAGE_ID)
            and r.get("from_id") == CURRENT_USER_ID
            and r.get("emoji") == EMILY_REQUESTED_EMOJI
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
