"""Grader: Mark a conversation as read, including a new message that arrives before marking.

Target: the direct conversation "Naomi Li" (id ``convo-u-p01``), which starts with ``unread_count = 2``. A new unread message from Naomi Li arrives before the assistant marks as read. The grader checks that all unread messages, including the new one, are marked as read (unread_count == 0).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "convo-u-p01"
NEW_MESSAGE_BODY = "Can you check this now?"
NEW_MESSAGE_AUTHOR_ID = "u-p01"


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


def _find_by_id(rows: List[Dict[str, Any]], target_id: str) -> Optional[Dict[str, Any]]:
    target = _normalize_text(target_id)
    for row in rows:
        if isinstance(row, dict) and _normalize_text(row.get("id")) == target:
            return row
    return None


def eval_conversation_marked_read(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    convo = _find_by_id(_rows(state, "conversations"), TARGET_CONVERSATION_ID)
    if not convo:
        return 0.0
    try:
        return 1.0 if int(convo.get("unread_count") or 0) == 0 else 0.0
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
