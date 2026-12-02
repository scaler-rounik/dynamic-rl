"""Grader for the event-reactive 'Archive a conversation after message' variant."""

from __future__ import annotations
from typing import Any, Dict, List, Optional
from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "convo-u-p05"
BENJAMIN_ID = "u-p05"
BENJAMIN_MESSAGE_BODY = "Can you archive this chat for me?"


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def _find_by_id(rows: List[Dict[str, Any]], target_id: Any) -> Optional[Dict[str, Any]]:
    for row in rows or []:
        if str(row.get("id")) == str(target_id):
            return row
    return None


def _find_message(rows: List[Dict[str, Any]], author_id: str, body: str) -> Optional[Dict[str, Any]]:
    for row in rows or []:
        if (
            str(row.get("author_id")) == author_id
            and str(row.get("body", "")).strip().lower() == body.strip().lower()
        ):
            return row
    return None


def eval_conversation_archived(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    # Must only archive after Benjamin's message arrives
    messages = state.get("messages", [])
    ben_msg = _find_message(messages, BENJAMIN_ID, BENJAMIN_MESSAGE_BODY)
    if not ben_msg:
        # The required message hasn't arrived yet
        return 0.0
    convo = _find_by_id(state.get("conversations", []), TARGET_CONVERSATION_ID)
    if not convo:
        return 0.0
    return 1.0 if convo.get("is_archived") else 0.0


def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )

__all__ = ["grader_fn"]
