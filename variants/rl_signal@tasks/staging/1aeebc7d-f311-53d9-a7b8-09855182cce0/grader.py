"""Grader for the 'Create a poll' atomic feature task.

Returns 1.0 once an outgoing poll message carrying the target question exists in
the target group conversation, else 0.0.
"""

from __future__ import annotations

import json
from typing import Any, Dict

from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "g-trip"
TARGET_QUESTION = "Which weekend works best?"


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


def eval_poll_created(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    target = _normalize_text(TARGET_QUESTION)
    for m in state.get("messages", []) or []:
        if m.get("conversation_id") == TARGET_CONVERSATION_ID and m.get("poll"):
            poll = _json_load(m.get("poll"))
            if isinstance(poll, dict) and _normalize_text(poll.get("question")) == target:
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
