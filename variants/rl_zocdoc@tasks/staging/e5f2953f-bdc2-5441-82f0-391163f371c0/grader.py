"""Grader for the 'Mark notifications as read' feature.

Returns 1.0 once every notification belonging to the current logged-in patient
user (patient_users.id = 1, external_id 2269f94b-be61-436b-ae93-251560170cf4 --
Margrett Tucker) has ``is_read`` truthy; otherwise 0.0.
"""

from __future__ import annotations

from typing import Any, Dict

from grader.utils import run_evaluation_criteria

# Primary-key id of the current logged-in patient user in the notifications table.
TARGET_USER_ID = 1


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "t", "yes", "y"}
    return bool(value)


def eval_notifications_marked_read(model_response, current_state, **kwargs) -> float:
    state = _unwrap_state(current_state)
    rows = [n for n in state.get("notifications", []) or []
            if str(n.get("user_id")) == str(TARGET_USER_ID)]
    if not rows:
        return 0.0
    return 1.0 if all(_as_bool(n.get("is_read")) for n in rows) else 0.0


def grader_fn(model_response, current_state, **kwargs):
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )


__all__ = ["grader_fn"]
