"""Grader for the 'Edit about text' feature task.

Validates that the current signed-in user's profile `about` text was updated to
the target value via Settings -> Profile -> About row -> Save.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from grader.utils import run_evaluation_criteria

CURRENT_USER_ID = "me-0001"

TARGET_ABOUT = "Out of office until Monday"


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def _rows(state: Dict[str, Any], table: str) -> List[Dict[str, Any]]:
    rows = state.get(table, [])
    return rows if isinstance(rows, list) else []


def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split()).strip().lower()


def _find_by_id(rows: List[Dict[str, Any]], row_id: Any) -> Optional[Dict[str, Any]]:
    for row in rows:
        if isinstance(row, dict) and str(row.get("id")) == str(row_id):
            return row
    return None


def eval_profile_about_updated(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    me = _find_by_id(_rows(state, "users"), CURRENT_USER_ID)
    if not me:
        return 0.0
    return 1.0 if _normalize_text(me.get("about")) == _normalize_text(TARGET_ABOUT) else 0.0


def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )


__all__ = ["grader_fn"]
