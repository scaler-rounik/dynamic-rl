"""Grader: verify the group's name (conversation title) was edited to match Donald's message."""

from __future__ import annotations
from typing import Any, Dict, List, Optional
from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "g-design"
DONALD_ID = "u-p16"
DONALD_MESSAGE_BODY = "Let's rename this group to \"Design Guild\""
EXPECTED_TITLE = "Design Guild"

def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().lower()

def _rows(state: Dict[str, Any], table: str):
    rows = state.get(table, [])
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]

def _find_by_id(rows, target_id):
    for row in rows:
        if isinstance(row, dict) and str(row.get("id")) == str(target_id):
            return row
    return None

def _find_donalds_message(state: Dict[str, Any]) -> Optional[str]:
    messages = _rows(state, "messages")
    for msg in messages:
        if (
            msg.get("conversation_id") == TARGET_CONVERSATION_ID
            and msg.get("author_id") == DONALD_ID
            and _normalize_text(msg.get("body")) == _normalize_text(DONALD_MESSAGE_BODY)
        ):
            # Extract the quoted name from the message body
            import re
            m = re.search(r'"([^"]+)"', msg.get("body", ""))
            if m:
                return m.group(1)
    return None

def eval_group_title_changed_to_donalds_message(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    convo = _find_by_id(_rows(state, "conversations"), TARGET_CONVERSATION_ID)
    if not convo:
        return 0.0
    expected_title = _find_donalds_message(state)
    if not expected_title:
        return 0.0
    return 1.0 if _normalize_text(convo.get("title")) == _normalize_text(expected_title) else 0.0

def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )

__all__ = ["grader_fn"]
