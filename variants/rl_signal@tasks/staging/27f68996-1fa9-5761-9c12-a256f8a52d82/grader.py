"""Grader for the 'Forward a message' atomic feature (event-reactive variant).

Returns 1.0 once the current user has forwarded a message whose body matches
TARGET_BODY into the target conversation (TARGET_CONVERSATION_ID) with the
is_forwarded flag set; 0.0 otherwise.
"""

from __future__ import annotations

from typing import Any, Dict

from grader.utils import run_evaluation_criteria

CURRENT_USER_ID = "me-0001"
TARGET_CONVERSATION_ID = "convo-u-p02"
TARGET_BODY = "ok this is genuinely great, thanks for sending"
NAOMI_CONVO_ID = "convo-u-p01"


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split()).casefold()


def _rows(state: Dict[str, Any], table: str) -> list:
    return state.get(table, []) or []


def eval_message_forwarded(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    target = _normalize_text(TARGET_BODY)
    for m in _rows(state, "messages"):
        if (
            m.get("conversation_id") == TARGET_CONVERSATION_ID
            and m.get("author_id") == CURRENT_USER_ID
            and m.get("is_forwarded")
            and _normalize_text(m.get("body")) == target
        ):
            # Must be forwarded from the direct chat with Naomi Li, not from any other chat
            # (the only way to check is that the original message with this body in convo-u-p01 is the one forwarded)
            # We can't check the source directly, but we can check that the message body matches and that the user did not forward from the group
            # So we accept only if the message in Sofia's chat is forwarded and the original message in convo-u-p01 exists and is outgoing from the user
            # (if the user forwarded the group message, there would be no outgoing message with this body in convo-u-p01)
            # So: require that the user has an outgoing message with this body in convo-u-p01
            found = False
            for orig in _rows(state, "messages"):
                if (
                    orig.get("conversation_id") == NAOMI_CONVO_ID
                    and orig.get("author_id") == CURRENT_USER_ID
                    and _normalize_text(orig.get("body")) == target
                ):
                    found = True
                    break
            if found:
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
