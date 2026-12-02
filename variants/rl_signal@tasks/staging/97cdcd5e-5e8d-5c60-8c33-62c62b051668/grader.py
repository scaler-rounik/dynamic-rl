TARGET_CONVERSATION_ID = "g-family"
VALENTIM_USER_ID = "u-p20"
CLAIRE_USER_ID = "u-p21"

def _unwrap_state(current_state):
    if "state" in current_state and isinstance(current_state["state"], dict):
        return current_state["state"]
    return current_state

def eval_both_members_added(model_response, current_state, **kwargs):
    state = _unwrap_state(current_state)
    found_valentim = False
    found_claire = False
    for m in state.get("conversation_members", []) or []:
        if m.get("conversation_id") == TARGET_CONVERSATION_ID and not m.get("has_left"):
            if m.get("user_id") == VALENTIM_USER_ID:
                found_valentim = True
            if m.get("user_id") == CLAIRE_USER_ID:
                found_claire = True
    return 1.0 if found_valentim and found_claire else 0.0

def grader_fn(model_response, current_state, **kwargs):
    return {"Both Valentim Santos (u-p20) and Claire Rose (u-p21) are active members of the 'Family ❤️' group (g-family)": eval_both_members_added(model_response, current_state, **kwargs)}

__all__ = ["grader_fn"]
