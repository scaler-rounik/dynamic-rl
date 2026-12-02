"""Grader for the "Update legal name" profile-settings feature.

Validates that the logged-in patient user's first name has been updated to the
target legal name via /patient/profile-settings -> "Name" section -> Edit -> Save.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from grader.utils import run_evaluation_criteria

# The logged-in patient user. config.current_user_id ->
# external_id "2269f94b-be61-436b-ae93-251560170cf4" -> patient_users.id = 1
# (the only patient_users row; current name "Margrett Tucker").
TARGET_USER_ID = 1


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def _rows(state: Dict[str, Any], table: str) -> List[Dict[str, Any]]:
    rows = state.get(table)
    return rows if isinstance(rows, list) else []


def _find_by_id(state: Dict[str, Any], table: str, target_id: Any) -> Optional[Dict[str, Any]]:
    for row in _rows(state, table):
        if isinstance(row, dict) and str(row.get("id")) == str(target_id):
            return row
    return None


def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().lower()


def eval_profile_first_name(model_response, current_state, **kwargs) -> float:
    state = _unwrap_state(current_state)
    TARGET_FIRST_NAME = "Elizabeth"
    user = _find_by_id(state, "patient_users", TARGET_USER_ID)
    if not user:
        return 0.0
    return 1.0 if _normalize_text(user.get("first_name")) == _normalize_text(TARGET_FIRST_NAME) else 0.0


def grader_fn(model_response, current_state, **kwargs):
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )


__all__ = ["grader_fn"]
