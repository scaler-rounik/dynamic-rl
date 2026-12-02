"""Grader for the event-reactive variant: Pin a conversation after Vanessa requests it in a message.

Returns 1.0 once the target conversation's ``is_pinned`` flag is truthy in the
live DB state, 0.0 otherwise.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "convo-u-p03"
VANESSA_ID = "u-p03"
PIN_REQUEST_TEXT = "Could you please pin this chat for me?"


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


def _find_message(state: Dict[str, Any], conversation_id: str, author_id: str, body: str) -> Optional[Dict[str, Any]]:
    for msg in _rows(state, "messages"):
        if (
            str(msg.get("conversation_id")) == conversation_id
            and str(msg.get("author_id")) == author_id
            and _normalize_text(msg.get("body")) == _normalize_text(body)
        ):
            return msg
    return None


def eval_conversation_pinned(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    # Only pass if Vanessa's pin request message is present
    msg = _find_message(state, TARGET_CONVERSATION_ID, VANESSA_ID, PIN_REQUEST_TEXT)
    if not msg:
        return 0.0
    convo = _find_by_id(_rows(state, "conversations"), TARGET_CONVERSATION_ID)
    if not convo:
        return 0.0
    return 1.0 if convo.get("is_pinned") else 0.0


def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )


__all__ = ["grader_fn"]
