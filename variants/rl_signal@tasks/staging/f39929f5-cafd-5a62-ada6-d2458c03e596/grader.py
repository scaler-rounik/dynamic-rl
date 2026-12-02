"""Grader for the event-reactive 'Archive a conversation' variant: must archive after new message arrives."""

from __future__ import annotations
from typing import Any, Dict, List, Optional
from grader.utils import run_evaluation_criteria

TARGET_CONVERSATION_ID = "convo-u-p05"
NEW_MESSAGE_BODY = "Please don't archive this chat yet!"
NEW_MESSAGE_AUTHOR_ID = "u-p05"

def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def _find_by_id(rows: List[Dict[str, Any]], target_id: Any) -> Optional[Dict[str, Any]]:
    for row in rows or []:
        if str(row.get("id")) == str(target_id):
            return row
    return None

def _find_message_by_body_and_author(messages: List[Dict[str, Any]], body: str, author_id: str) -> Optional[Dict[str, Any]]:
    for msg in messages or []:
        if (msg.get("body", "").strip().lower() == body.strip().lower() and
            str(msg.get("author_id")) == str(author_id)):
            return msg
    return None

def eval_conversation_archived(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    convo = _find_by_id(state.get("conversations", []), TARGET_CONVERSATION_ID)
    if not convo:
        return 0.0
    # Must only pass if the new message from Benjamin Jones is present
    messages = state.get("messages", [])
    msg = _find_message_by_body_and_author(messages, NEW_MESSAGE_BODY, NEW_MESSAGE_AUTHOR_ID)
    if not msg:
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
