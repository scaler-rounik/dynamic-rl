"""Grader for the event-reactive variant of 'Accept a message request'.

Checks that after accepting the message request from Antje Bast, the conversation is no longer a message request (removal_stage is NULL) and all messages, including any new message from Antje, have been wiped.
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional
from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "convo-u-p07"
ANTJE_ID = "u-p07"
ANTJE_NEW_BODY = "Could you send me the PDF again?"


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split()).strip().lower()

def _rows(state: Dict[str, Any], table: str) -> List[Dict[str, Any]]:
    rows = state.get(table, [])
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []

def _find_by_id(rows: List[Dict[str, Any]], target_id: Any) -> Optional[Dict[str, Any]]:
    target = _normalize_text(target_id)
    for row in rows:
        if _normalize_text(row.get("id")) == target:
            return row
    return None

def eval_message_request_accepted(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    convo = _find_by_id(_rows(state, "conversations"), TARGET_CONVERSATION_ID)
    if not convo:
        return 0.0
    # There must be no messages left in the conversation, including any new message from Antje
    has_messages = any(
        _normalize_text(m.get("conversation_id")) == _normalize_text(TARGET_CONVERSATION_ID)
        for m in _rows(state, "messages")
    )
    return 1.0 if (not convo.get("removal_stage") and not has_messages) else 0.0

def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )

__all__ = ["grader_fn"]
