"""Grader for the 'Remove a saved provider' feature task."""

from __future__ import annotations

from typing import Any, Dict

from grader.utils import run_evaluation_criteria


def _unwrap_state(current_state: Dict[str, Any]) -> Dict[str, Any]:
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state


def eval_provider_unsaved(model_response, current_state, **kwargs) -> float:
    state = _unwrap_state(current_state)
    TARGET_PROVIDER_ID = 122  # Dr. Alan Shah, MD, FACC, FACP — in the seed's saved list
    for s in state.get("saved_providers", []) or []:
        if str(s.get("provider_id")) == str(TARGET_PROVIDER_ID):
            return 0.0  # still saved -> action not performed
    return 1.0


def grader_fn(model_response: str, current_state: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    return run_evaluation_criteria(
        model_response=model_response,
        current_state=current_state,
        eval_globals=globals(),
        **kwargs,
    )


__all__ = ["grader_fn"]
