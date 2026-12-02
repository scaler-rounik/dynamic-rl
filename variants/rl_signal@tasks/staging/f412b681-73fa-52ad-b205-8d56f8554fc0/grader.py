"""Grader: Send a reply (quote) to a message in a direct conversation.

A quote-reply persists a new message whose `quote_message_id` points at the
message being replied to. The reply is authored by the current user
(`me-0001`) inside the target conversation. The grader passes once such a
message exists.
"""

from __future__ import annotations

from typing import Any, Dict

from grader.utils import run_evaluation_criteria

# Current signed-in user (matches backend config default `current_user_id`).
CURRENT_USER_ID = "me-0001"
# Direct conversation with "Naomi Li".
TARGET_CONVERSATION_ID = "convo-u-p01"
# Naomi Li's first message in that conversation: "morning! ☕".
TARGET_QUOTED_MESSAGE_ID = "convo-u-p01-0000"


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def eval_reply_message_sent(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> float:
    state = _unwrap_state(current_state)
    # Find the message Donald Edwards sent in Design Guild to get expected text
    donald_text = None
    for m in state.get("messages", []) or []:
        if m.get("conversation_id") == "g-design" and m.get("author_id") == "u-p16":
            donald_text = m.get("body")
            break
    # Check for a message in convo-u-p01 authored by current user quoting Naomi's first message
    for m in state.get("messages", []) or []:
        if (
            m.get("conversation_id") == TARGET_CONVERSATION_ID
            and m.get("author_id") == CURRENT_USER_ID
            and str(m.get("quote_message_id")) == str(TARGET_QUOTED_MESSAGE_ID)
            and donald_text is not None
            and m.get("body") and m.get("body").strip().lower() == donald_text.strip().lower()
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
