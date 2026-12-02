"""Grader for the event-reactive 'Mute a conversation for one hour if Naomi asks' variant.

Returns 1.0 if the target conversation (Naomi Li / convo-u-p01) has been muted (is_muted truthy)
and mute_expires_at is within 5 minutes of one hour from now; 0.0 otherwise.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
import time

from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "convo-u-p01"
ONE_HOUR_MS = 60 * 60 * 1000
FIVE_MINUTES_MS = 5 * 60 * 1000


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
    return rows if isinstance(rows, list) else []


def _find_by_id(rows: List[Dict[str, Any]], target_id: Any) -> Optional[Dict[str, Any]]:
    target = _normalize_text(target_id)
    for row in rows:
        if isinstance(row, dict) and _normalize_text(row.get("id")) == target:
            return row
    return None


def eval_conversation_muted_one_hour(
    model_response: str, current_state: Dict[str, Any], **kwargs: Any
) -> float:
    state = _unwrap_state(current_state)
    convo = _find_by_id(_rows(state, "conversations"), TARGET_CONVERSATION_ID)
    if not convo or not convo.get("is_muted"):
        return 0.0
    mute_expires_at = convo.get("mute_expires_at")
    if not isinstance(mute_expires_at, (int, float)):
        return 0.0
    now_ms = int(time.time() * 1000)
    # Accept mute_expires_at within 5 minutes of one hour from now
    lower = now_ms + ONE_HOUR_MS - FIVE_MINUTES_MS
    upper = now_ms + ONE_HOUR_MS + FIVE_MINUTES_MS
    return 1.0 if lower <= mute_expires_at <= upper else 0.0


def grader_fn(
    model_response: str, current_state: Dict[str, Any], **kwargs: Any
) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )


__all__ = ["grader_fn"]
