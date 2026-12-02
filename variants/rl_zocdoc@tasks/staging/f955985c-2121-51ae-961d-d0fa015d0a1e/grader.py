"""Grader for the 'Cancel an appointment' patient feature."""

from __future__ import annotations

from typing import Any, Dict, List

from grader.utils import run_evaluation_criteria


# Target chosen from the current DB state so the grader returns 0.0 now and 1.0
# after the agent cancels the appointment via the Modify Visit -> Cancel flow.
#   The appointments row public_id="app_past_cancelled_7c40" (Dr. Amy Huang, MD)
#   currently has status="cancelled" (British spelling used for seeded history),
#   which does NOT equal the "canceled" status the cancel endpoint writes. The
#   already-"canceled" seed row (app_cancel_7b2e9c41) is intentionally NOT used
#   here because it would score 1.0 on the initial state.
TARGET_PUBLIC_ID = "app_past_cancelled_7c40"  # appointment being canceled


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().casefold()


def _rows(state: Dict[str, Any], table: str) -> List[Dict[str, Any]]:
    rows = state.get(table)
    if isinstance(rows, list):
        return [row for row in rows if isinstance(row, dict)]
    return []


def eval_appointment_canceled(model_response, current_state, **kwargs) -> float:
    state = _unwrap_state(current_state)
    appt = None
    for a in _rows(state, "appointments"):
        if _normalize_text(a.get("public_id")) == _normalize_text(TARGET_PUBLIC_ID):
            appt = a
            break
    if not appt:
        return 0.0
    return 1.0 if _normalize_text(appt.get("status")) == "canceled" else 0.0


def grader_fn(model_response, current_state, **kwargs):
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )


__all__ = ["grader_fn"]
