from __future__ import annotations
from typing import Any, Dict, List, Optional
from grader.utils import run_evaluation_criteria

CURRENT_USER_ID = "me-0001"
WHATSAPP_GROUP_ID = "g-whatsapp"
CLODOMIRO_ID = "u-p23"

# The event message content
CLODOMIRO_MESSAGE = "Set your About text to: Out of office until Monday"

# Extract the about text from Clodomiro's message (after the colon and space)
def _extract_about_from_message(msg: str) -> str:
    if ": " in msg:
        return msg.split(": ", 1)[1].strip()
    return msg.strip()

def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def _rows(state: Dict[str, Any], table: str) -> List[Dict[str, Any]]:
    rows = state.get(table, [])
    return rows if isinstance(rows, list) else []

def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split()).strip().lower()

def _find_by_id(rows: List[Dict[str, Any]], row_id: Any) -> Optional[Dict[str, Any]]:
    for row in rows:
        if isinstance(row, dict) and str(row.get("id")) == str(row_id):
            return row
    return None

def _find_clodomiro_message(state: Dict[str, Any]) -> Optional[str]:
    for msg in _rows(state, "messages"):
        if (
            msg.get("conversation_id") == WHATSAPP_GROUP_ID
            and msg.get("author_id") == CLODOMIRO_ID
            and _normalize_text(msg.get("body")) == _normalize_text(CLODOMIRO_MESSAGE)
        ):
            return msg.get("body")
    return None

def eval_profile_about_updated_to_clodomiro_message(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    me = _find_by_id(_rows(state, "users"), CURRENT_USER_ID)
    clodomiro_msg = _find_clodomiro_message(state)
    if not me or not clodomiro_msg:
        return 0.0
    expected_about = _extract_about_from_message(clodomiro_msg)
    return 1.0 if _normalize_text(me.get("about")) == _normalize_text(expected_about) else 0.0

def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )

__all__ = ["grader_fn"]
