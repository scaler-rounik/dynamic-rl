"""Grader for the 'Send a text message' atomic feature task (event-reactive variant).

Returns 1.0 once the current user has sent an outgoing text message with the
target body to the target conversation; 0.0 otherwise.
"""

from __future__ import annotations

from typing import Any, Dict, List

from grader.utils import run_evaluation_criteria

# Seeded 'me' user the UI is signed in as (see backend/app/config.py).
CURRENT_USER_ID = "me-0001"

# Direct conversation with Naomi Li (conversations.id == 'convo-u-p01').
TARGET_CONVERSATION_ID = "convo-u-p01"

# The exact body the agent must send.
TARGET_BODY = "Running five minutes late, be right there"


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split()).strip().lower()


def _rows(state: Dict[str, Any], table: str) -> List[Dict[str, Any]]:
    rows = state.get(table)
    return rows if isinstance(rows, list) else []


def eval_text_message_sent(
    model_response: str, current_state: Dict[str, Any], **kwargs: Any
) -> float:
    state = _unwrap_state(current_state)
    target = _normalize_text(TARGET_BODY)
    for m in _rows(state, "messages"):
        if (
            m.get("conversation_id") == TARGET_CONVERSATION_ID
            and m.get("author_id") == CURRENT_USER_ID
            and m.get("type") == "outgoing"
            and not m.get("deleted_for_everyone")
            and not m.get("system_event")
            and _normalize_text(m.get("body")) == target
        ):
            return 1.0
    return 0.0


def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )


__all__ = ["grader_fn"]
