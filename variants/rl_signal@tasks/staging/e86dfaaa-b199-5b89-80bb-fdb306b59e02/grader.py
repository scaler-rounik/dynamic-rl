"""Grader for: Set the disappearing-messages timer (event-reactive: wait for Sofia's request)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
import re
from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "convo-u-p02"
SOFIA_ID = "u-p02"
SOFIA_TIMER_REQUEST_BODY = "Can you set our disappearing messages timer to 1 week?"
TARGET_EXPIRATION_SECONDS = 604800  # 1 week


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def _find_by_id(rows: List[Dict[str, Any]], target_id: str) -> Optional[Dict[str, Any]]:
    if not isinstance(rows, list):
        return None
    for row in rows:
        if isinstance(row, dict) and str(row.get("id")) == str(target_id):
            return row
    return None


def _find_message_by_author_and_body(rows: List[Dict[str, Any]], author_id: str, body: str) -> Optional[Dict[str, Any]]:
    for row in rows or []:
        if (
            isinstance(row, dict)
            and str(row.get("author_id")) == author_id
            and str(row.get("body", "")).strip().lower() == body.strip().lower()
        ):
            return row
    return None


def eval_disappearing_timer_set(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    convo = _find_by_id(state.get("conversations", []), TARGET_CONVERSATION_ID)
    if not convo:
        return 0.0
    # Only pass if the timer is set to 1 week (604800 seconds)
    try:
        return 1.0 if int(convo.get("expiration_seconds") or 0) == TARGET_EXPIRATION_SECONDS else 0.0
    except (TypeError, ValueError):
        return 0.0


def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )


__all__ = ["grader_fn"]
