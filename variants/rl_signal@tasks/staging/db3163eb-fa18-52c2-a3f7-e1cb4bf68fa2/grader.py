"""Grader: verify the group description was set to exactly the text Emily Mitchell sent in the group chat."""

from __future__ import annotations
from typing import Any, Dict, List, Optional
from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "g-design"
EMILY_ID = "u-p18"

def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def _rows(state: Dict[str, Any], table: str) -> List[Dict[str, Any]]:
    value = state.get(table, [])
    return value if isinstance(value, list) else []

def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().lower()

def _find_by_id(rows: List[Dict[str, Any]], target_id: Any) -> Optional[Dict[str, Any]]:
    for row in rows:
        if str(row.get("id")) == str(target_id):
            return row
    return None

def _find_emily_message(state: Dict[str, Any]) -> Optional[str]:
    for msg in _rows(state, "messages"):
        if (
            msg.get("conversation_id") == TARGET_CONVERSATION_ID
            and msg.get("author_id") == EMILY_ID
            and isinstance(msg.get("body"), str)
        ):
            return msg["body"]
    return None

def eval_group_description_matches_emily_message(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    convo = _find_by_id(_rows(state, "conversations"), TARGET_CONVERSATION_ID)
    emily_message = _find_emily_message(state)
    if not convo or not emily_message:
        return 0.0
    return 1.0 if _normalize_text(convo.get("description")) == _normalize_text(emily_message) else 0.0

def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )

__all__ = ["grader_fn"]
