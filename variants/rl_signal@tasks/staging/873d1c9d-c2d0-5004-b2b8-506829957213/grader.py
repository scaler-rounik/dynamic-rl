"""Grader for the event-reactive 'Block a conversation after Deeksha's reason' variant."""

from __future__ import annotations
from typing import Any, Dict, List, Optional
from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "convo-u-p04"
REASON_AUTHOR_ID = "u-p04"
REASON_BODY = "I need you to stop messaging me."


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def _rows(state: Dict[str, Any], table: str) -> List[Dict[str, Any]]:
    rows = state.get(table, [])
    return rows if isinstance(rows, list) else []

def _find_by_id(rows: List[Dict[str, Any]], entity_id: str) -> Optional[Dict[str, Any]]:
    for row in rows:
        if isinstance(row, dict) and row.get("id") == entity_id:
            return row
    return None

def _find_message(state: Dict[str, Any], author_id: str, body: str) -> Optional[Dict[str, Any]]:
    for msg in _rows(state, "messages"):
        if (
            msg.get("conversation_id") == TARGET_CONVERSATION_ID
            and msg.get("author_id") == author_id
            and isinstance(msg.get("body"), str)
            and msg["body"].strip().lower() == body.strip().lower()
        ):
            return msg
    return None

def eval_conversation_blocked(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    convo = _find_by_id(_rows(state, "conversations"), TARGET_CONVERSATION_ID)
    if not convo:
        return 0.0
    return 1.0 if convo.get("is_blocked") else 0.0

def eval_reason_message_present(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    msg = _find_message(state, REASON_AUTHOR_ID, REASON_BODY)
    return 1.0 if msg is not None else 0.0

def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )

__all__ = ["grader_fn"]
