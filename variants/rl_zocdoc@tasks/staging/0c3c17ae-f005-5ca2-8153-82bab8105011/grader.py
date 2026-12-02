"""Grader: mark a booking draft as self-pay on the review-and-book page, noticing a new provider review arrival."""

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
    return " ".join(str(value).strip().lower().split())


def _rows(state: Dict[str, Any], table: str) -> List[Dict[str, Any]]:
    rows = state.get(table, []) or []
    return rows if isinstance(rows, list) else []


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "t"}
    return bool(value)


def eval_booking_draft_selfpay(model_response, current_state, **kwargs) -> float:
    state = _unwrap_state(current_state)
    TARGET_PROVIDER_ID = 3098  # the draft being edited (Dr. Elizabeth Hopson, MD)
    draft = None
    for d in state.get("booking_drafts", []) or []:
        if str(d.get("provider_id")) == str(TARGET_PROVIDER_ID):
            draft = d
            break
    if not draft:
        return 0.0
    return 1.0 if _as_bool(draft.get("insurance_self_pay")) else 0.0


def grader_fn(model_response, current_state, **kwargs):
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )


__all__ = ["grader_fn"]
