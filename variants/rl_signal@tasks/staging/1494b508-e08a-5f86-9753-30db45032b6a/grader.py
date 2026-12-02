"""Grader for the event-reactive 'Mark a conversation as unread' task with possible new incoming message."""

from __future__ import annotations
from typing import Any, Dict, List, Optional
from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "convo-u-p02"
SOFIA_USER_ID = "u-p02"
NEW_MESSAGE_BODY = "Just checking in before dinner!"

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

def _has_unread_message_from_sofia(state: Dict[str, Any]) -> bool:
    for msg in _rows(state, "messages"):
        if (
            _normalize_text(msg.get("conversation_id")) == _normalize_text(TARGET_CONVERSATION_ID)
            and _normalize_text(msg.get("author_id")) == _normalize_text(SOFIA_USER_ID)
            and _normalize_text(msg.get("body")) == _normalize_text(NEW_MESSAGE_BODY)
            and (msg.get("read_status", "read").lower() != "read")
        ):
            return True
    return False

def eval_conversation_marked_unread_or_unread_message(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    convo = _find_by_id(_rows(state, "conversations"), TARGET_CONVERSATION_ID)
    if not convo:
        return 0.0
    marked_unread = convo.get("marked_unread", False)
    has_unread = _has_unread_message_from_sofia(state)
    # If Sofia's new message is present and unread, marked_unread must be false (no manual unread flag needed)
    if has_unread:
        return 1.0 if not marked_unread else 0.0
    # Otherwise, marked_unread must be true
    return 1.0 if marked_unread else 0.0

def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )

__all__ = ["grader_fn"]
