"""Grader for the 'Pin a message' feature task with wait-and-use event."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from grader.utils import run_evaluation_criteria

TARGET_MESSAGE_ID = "convo-u-p01-0004"

EXPECTED_DURATION_MESSAGE_BODY = "Please pin that message for 2 hours."


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def _find_by_id(rows: List[Dict[str, Any]], target_id: str) -> Optional[Dict[str, Any]]:
    for row in rows or []:
        if isinstance(row, dict) and row.get("id") == target_id:
            return row
    return None


def _find_message_by_body_and_author(rows: List[Dict[str, Any]], body: str, author_id: str) -> Optional[Dict[str, Any]]:
    for row in rows or []:
        if (isinstance(row, dict) and row.get("body", "").strip().lower() == body.strip().lower()
            and row.get("author_id") == author_id):
            return row
    return None


def eval_message_pinned(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    msg = _find_by_id(state.get("messages", []), TARGET_MESSAGE_ID)
    if not msg:
        return 0.0
    return 1.0 if msg.get("is_pinned") else 0.0


def eval_used_correct_duration(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    # Check that the assistant used the duration Naomi specified in her message
    state = _unwrap_state(current_state)
    # Find Naomi's duration message
    duration_msg = _find_message_by_body_and_author(state.get("messages", []), EXPECTED_DURATION_MESSAGE_BODY, "u-p01")
    if not duration_msg:
        return 0.0
    # Check if the system inserted a pin system event message referencing the pinned message and duration
    # We assume the system event message has system_event="pin" and may mention the duration in body
    for msg in state.get("messages", []):
        if msg.get("system_event") == "pin" and msg.get("body") and "2 hours" in msg.get("body"):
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
