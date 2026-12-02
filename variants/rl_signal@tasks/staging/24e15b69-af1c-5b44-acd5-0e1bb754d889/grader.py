"""Grader for the event-reactive 'Add members to a group' variant: add the contact Ronald Nelson requests in his message to the group.

Checks that the contact named in RONALD_REQUESTED_CONTACT_NAME (from Ronald's message) is now an active member of the group 'Family ❤️' (g-family).
"""

from __future__ import annotations
from typing import Any, Dict
from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "g-family"
RONALD_REQUESTED_CONTACT_NAME = "Valentim Santos"
RONALD_REQUESTED_USER_ID = "u-p20"
RONALD_MESSAGE_BODY = "Hey, can you add Valentim Santos to the group?"
RONALD_AUTHOR_ID = "u-p14"


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def eval_group_member_added(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    # Check that the requested user is now a member of the group
    for m in state.get("conversation_members", []) or []:
        if (
            m.get("conversation_id") == TARGET_CONVERSATION_ID
            and m.get("user_id") == RONALD_REQUESTED_USER_ID
            and not m.get("has_left")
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
