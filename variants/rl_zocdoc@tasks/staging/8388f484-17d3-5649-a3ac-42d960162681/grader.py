"""Grader: Report an issue with a past appointment."""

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
    if not isinstance(rows, list):
        return []
    return rows


def eval_issue_report_submitted(model_response, current_state, **kwargs) -> float:
    state = _unwrap_state(current_state)
    TARGET_APPT_PUBLIC_ID = "app_past_norating_3b81"  # appointment the report is about
    TARGET_ISSUE_TYPE_ID = 4  # report_issue_types.id (e.g. "Office experience")
    # Resolve the appointment's integer id from its public_id.
    appt = None
    for a in _rows(state, "appointments"):
        if _normalize_text(a.get("public_id")) == _normalize_text(TARGET_APPT_PUBLIC_ID):
            appt = a
            break
    if not appt:
        return 0.0
    for r in _rows(state, "appointment_issue_reports"):
        if (str(r.get("appointment_id")) == str(appt.get("id"))
                and str(r.get("issue_type_id")) == str(TARGET_ISSUE_TYPE_ID)):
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
