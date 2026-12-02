"""Grader for the event-reactive 'Mark a conversation as unread' variant."""

from __future__ import annotations
from typing import Any, Dict, List, Optional
import re
from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "convo-u-p02"
SOFIA_USER_ID = "u-p02"
SOFIA_NEW_BODY = "Just checking in, how are you?"

def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split()).strip().lower()

def _rows(state: Dict[str, Any], table: str) -> List[Dict[str, Any]]:
    rows = state.get(table, [])
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []

def _find_by_id(rows: List[Dict[str, Any]], target_id: Any) -> Optional[Dict[str, Any]]:
    target = _normalize_text(target_id)
    for row in rows:
        if _normalize_text(row.get("id")) == target:
            return row
    return None

def _find_message(state: Dict[str, Any], conversation_id: str, author_id: str, body: str) -> Optional[Dict[str, Any]]:
    for msg in _rows(state, "messages"):
        if (
            _normalize_text(msg.get("conversation_id")) == _normalize_text(conversation_id)
            and _normalize_text(msg.get("author_id")) == _normalize_text(author_id)
            and _normalize_text(msg.get("body")) == _normalize_text(body)
        ):
            return msg
    return None

def eval_conversation_marked_unread_conditional(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    convo = _find_by_id(_rows(state, "conversations"), TARGET_CONVERSATION_ID)
    if not convo:
        return 0.0
    # Did Sofia's new message arrive?
    sofia_msg = _find_message(state, TARGET_CONVERSATION_ID, SOFIA_USER_ID, SOFIA_NEW_BODY)
    if sofia_msg:
        # If Sofia's message arrived, marked_unread must remain false (do nothing)
        return 1.0 if not convo.get("marked_unread") else 0.0
    else:
        # If no new message, must mark as unread
        return 1.0 if convo.get("marked_unread") else 0.0

def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )

__all__ = ["grader_fn"]
