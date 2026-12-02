"""Grader for the "Save a provider" feature validation task.

Verifies that the target provider has been added to the current user's saved
providers list (the ``saved_providers`` table).
"""

from __future__ import annotations

from typing import Any, Dict, List

from grader.utils import run_evaluation_criteria

# Current logged-in patient user (patient_users.id == 1, external_id
# 2269f94b-be61-436b-ae93-251560170cf4 -> "Margrett Tucker"). The
# ``saved_providers.user_id`` column references ``patient_users.id``.
TARGET_USER_ID = 1


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split()).strip().lower()


def _rows(state: Dict[str, Any], table: str) -> List[Dict[str, Any]]:
    rows = state.get(table, []) or []
    return rows if isinstance(rows, list) else []


def eval_provider_saved(model_response, current_state, **kwargs) -> float:
    state = _unwrap_state(current_state)
    TARGET_PROVIDER_ID = 1  # provider to be saved (not in the seed's saved list)
    for s in state.get("saved_providers", []) or []:
        if (str(s.get("provider_id")) == str(TARGET_PROVIDER_ID)
                and str(s.get("user_id")) == str(TARGET_USER_ID)):
            return 1.0
    return 0.0


def grader_fn(model_response, current_state, **kwargs):
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )


__all__ = ["grader_fn"]
