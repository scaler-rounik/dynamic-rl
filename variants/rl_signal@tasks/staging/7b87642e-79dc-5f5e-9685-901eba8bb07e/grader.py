from __future__ import annotations
from typing import Any, Dict, List, Optional
from grader.utils import run_evaluation_criteria

CURRENT_USER_ID = "me-0001"
AUTHOR_ID = "u-p23"
MESSAGE_BODY = "Set your About text to: Out of office until Monday"
EXPECTED_ABOUT = "Out of office until Monday"


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def _rows(state: Dict[str, Any], table: str):
    rows = state.get(table, [])
    return rows if isinstance(rows, list) else []

def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split()).strip().lower()

def _find_by_id(rows, row_id):
    for row in rows:
        if isinstance(row, dict) and str(row.get("id")) == str(row_id):
            return row
    return None

def _find_message_by_author_and_body(messages, author_id, body):
    for msg in messages:
        if (
            str(msg.get("author_id")) == str(author_id)
            and _normalize_text(msg.get("body")) == _normalize_text(body)
        ):
            return msg
    return None

def eval_profile_about_updated_to_message(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    me = _find_by_id(_rows(state, "users"), CURRENT_USER_ID)
    if not me:
        return 0.0
    # Find the WhatsApp message from Clodomiro
    messages = _rows(state, "messages")
    msg = _find_message_by_author_and_body(messages, AUTHOR_ID, MESSAGE_BODY)
    if not msg:
        return 0.0
    # Extract the about text from the message body (after colon)
    if ":" in MESSAGE_BODY:
        about_text = MESSAGE_BODY.split(":", 1)[1].strip()
    else:
        about_text = MESSAGE_BODY.strip()
    return 1.0 if _normalize_text(me.get("about")) == _normalize_text(about_text) else 0.0

def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )

__all__ = ["grader_fn"]
