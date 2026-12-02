"""Grader: verify the group's name (conversation title) was edited."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "g-design"
TARGET_TITLE = "Design Guild"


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
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def _find_by_id(rows: List[Dict[str, Any]], target_id: Any) -> Optional[Dict[str, Any]]:
    for row in rows:
        if isinstance(row, dict) and str(row.get("id")) == str(target_id):
            return row
    return None


def eval_group_title_changed(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    convo = _find_by_id(_rows(state, "conversations"), TARGET_CONVERSATION_ID)
    if not convo:
        return 0.0
    return 1.0 if _normalize_text(convo.get("title")) == _normalize_text(TARGET_TITLE) else 0.0


def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )


__all__ = ["grader_fn"]
