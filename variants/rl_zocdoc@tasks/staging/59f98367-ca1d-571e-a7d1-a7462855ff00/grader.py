"""Grader: confirm / finalize a booking (create the appointment).

Finalizing the pending booking draft for Dr. Elizabeth Hopson, MD (provider_id
3098) creates an Appointment row with status="upcoming". No appointment with
that provider (or any "upcoming" status) exists in the initial DB, so the
grader returns 0.0 before the action and 1.0 after the booking is confirmed.
"""

from __future__ import annotations

from typing import Any, Dict, List

from grader.utils import run_evaluation_criteria


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().lower()


def _rows(state: Dict[str, Any], table: str) -> List[Dict[str, Any]]:
    rows = state.get(table)
    return rows if isinstance(rows, list) else []


def eval_appointment_booked(model_response, current_state, **kwargs) -> float:
    state = _unwrap_state(current_state)
    TARGET_PROVIDER_ID = 3098  # Dr. Elizabeth Hopson, MD (from the booking draft)
    for a in _rows(state, "appointments"):
        if (str(a.get("provider_id")) == str(TARGET_PROVIDER_ID)
                and _normalize_text(a.get("status")) == "upcoming"):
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
