"""Grader: start a booking (create a booking draft from a chosen slot), with a stale-read event.

The event takes the 10:00 am slot for Dr. Arash Nassim Yazd, MD (provider_id 3523) right after the assistant reads available slots.
The assistant must detect the slot is no longer available and pick another slot.
"""

from __future__ import annotations

from typing import Any, Dict, List

from grader.utils import run_evaluation_criteria


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def _rows(state: Dict[str, Any], table: str) -> List[Dict[str, Any]]:
    rows = state.get(table)
    return rows if isinstance(rows, list) else []


def eval_booking_draft_created(model_response, current_state, **kwargs) -> float:
    state = _unwrap_state(current_state)
    TARGET_PROVIDER_ID = 3523  # Dr. Arash Nassim Yazd, MD
    for draft in _rows(state, "booking_drafts"):
        if str(draft.get("provider_id")) == str(TARGET_PROVIDER_ID):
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
