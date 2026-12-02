"""Grader for the event-reactive 'Pin a message' variant: pin the latest message from Naomi Li after her request."""

from __future__ import annotations
from typing import Any, Dict, List, Optional
from grader.utils import run_evaluation_criteria

NAOMI_ID = "u-p01"


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def _find_latest_naomi_li_message(messages: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    naomi_msgs = [m for m in messages if m.get("author_id") == NAOMI_ID]
    if not naomi_msgs:
        return None
    # Sort by timestamp descending, pick the latest
    naomi_msgs.sort(key=lambda m: m.get("timestamp", 0), reverse=True)
    return naomi_msgs[0]


def eval_latest_naomi_li_message_pinned(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    messages = state.get("messages", [])
    msg = _find_latest_naomi_li_message(messages)
    if not msg:
        return 0.0
    return 1.0 if msg.get("is_pinned") else 0.0


def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )

__all__ = ["grader_fn"]
