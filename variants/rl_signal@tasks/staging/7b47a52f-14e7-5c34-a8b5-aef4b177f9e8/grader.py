"""Grader for the event-reactive variant: Pin a conversation after a new message arrives from Vanessa Rauscher.

Returns 1.0 once the target conversation's ``is_pinned`` flag is truthy in the
live DB state, 0.0 otherwise.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from grader.utils import run_evaluation_criteria

# convo-u-p03 == "Vanessa Rauscher" (direct, is_pinned=0 in the seed state).
TARGET_CONVERSATION_ID = "convo-u-p03"
NEW_MESSAGE_BODY = "Let's sync up at 6pm?"
NEW_MESSAGE_AUTHOR_ID = "u-p03"

def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().lower()

def _rows(state: Dict[str, Any], table: str) -> List[Dict[str, Any]]:
    rows = state.get(table, [])
    return rows if isinstance(rows, list) else []

def _find_by_id(rows: List[Dict[str, Any]], target_id: Any) -> Optional[Dict[str, Any]]:
    for row in rows:
        if isinstance(row, dict) and str(row.get("id")) == str(target_id):
            return row
    return None

def _find_message(rows: List[Dict[str, Any]], author_id: str, body: str) -> Optional[Dict[str, Any]]:
    body_norm = _normalize_text(body)
    for row in rows:
        if (
            str(row.get("author_id")) == author_id
            and _normalize_text(row.get("body")) == body_norm
        ):
            return row
    return None

def eval_conversation_pinned(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    convo = _find_by_id(_rows(state, "conversations"), TARGET_CONVERSATION_ID)
    if not convo:
        return 0.0
    return 1.0 if convo.get("is_pinned") else 0.0

def eval_message_arrived(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    messages = _rows(state, "messages")
    msg = _find_message(messages, NEW_MESSAGE_AUTHOR_ID, NEW_MESSAGE_BODY)
    return 1.0 if msg else 0.0

def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    # Only require the conversation to be pinned (message arrival is enforced by the event system)
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )

__all__ = ["grader_fn"]
