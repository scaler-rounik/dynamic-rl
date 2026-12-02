"""Grader for the event-reactive 'Block a conversation' variant: must block after reading Deeksha's new message."""

from __future__ import annotations
from typing import Any, Dict, List, Optional
from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "convo-u-p04"
NEW_MESSAGE_BODY = "I hope we can talk this out before you block me."
NEW_MESSAGE_AUTHOR_ID = "u-p04"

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

def _find_message_by_body_and_author(rows: List[Dict[str, Any]], body: str, author_id: str) -> Optional[Dict[str, Any]]:
    for row in rows:
        if (
            isinstance(row, dict)
            and isinstance(row.get("body"), str)
            and row.get("body").strip().lower() == body.strip().lower()
            and row.get("author_id") == author_id
        ):
            return row
    return None

def eval_conversation_blocked(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    convo = _find_by_id(_rows(state, "conversations"), TARGET_CONVERSATION_ID)
    if not convo:
        return 0.0
    return 1.0 if convo.get("is_blocked") else 0.0

def eval_new_message_was_read(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    messages = _rows(state, "messages")
    msg = _find_message_by_body_and_author(messages, NEW_MESSAGE_BODY, NEW_MESSAGE_AUTHOR_ID)
    if not msg:
        return 0.0
    # Consider the message read if its read_status is 'read' or send_state is 'read'
    if msg.get("read_status", "").lower() == "read":
        return 1.0
    if msg.get("send_state", "").lower() == "read":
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
