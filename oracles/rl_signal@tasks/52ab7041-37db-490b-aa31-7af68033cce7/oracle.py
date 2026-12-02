"""Accept the message request from Antje Bast by deleting the chat first (to revert it to a message request)
and then accepting it, ensuring the conversation is accepted and messages wiped."""

from oracle_api import run

TARGET_CONVO_ID = "convo-u-p07"

def solve(api) -> str:
    # Fetch the conversation detail to check current removal_stage and messages
    resp = api.get(f"/api/conversations/{TARGET_CONVO_ID}")
    if not resp.ok:
        return "Failed to fetch the conversation."
    convo = resp.body

    removal_stage = convo.get("removal_stage")
    # Check if messages exist for this conversation
    resp_msgs = api.get(f"/api/conversations/{TARGET_CONVO_ID}/messages")
    if not resp_msgs.ok:
        return "Failed to fetch messages."
    messages = resp_msgs.body if isinstance(resp_msgs.body, list) else []

    # If conversation is accepted and no messages remain, task is done
    if not removal_stage and len(messages) == 0:
        return "Message request from Antje Bast is already accepted."

    # If conversation is accepted but messages remain, this is initial state (not accepted yet)
    # We must delete the chat first to revert it to a message request (removal_stage set, messages wiped)
    if not removal_stage and len(messages) > 0:
        # Delete the chat to revert to message request
        del_resp = api.delete(f"/api/conversations/{TARGET_CONVO_ID}")
        if not del_resp.ok:
            # Possibly already deleted by concurrent process, re-check state
            resp = api.get(f"/api/conversations/{TARGET_CONVO_ID}")
            if not resp.ok:
                return "Failed to fetch conversation after delete attempt."
            convo = resp.body
            removal_stage = convo.get("removal_stage")
            resp_msgs = api.get(f"/api/conversations/{TARGET_CONVO_ID}/messages")
            if not resp_msgs.ok:
                return "Failed to fetch messages after delete attempt."
            messages = resp_msgs.body if isinstance(resp_msgs.body, list) else []
            if removal_stage and len(messages) == 0:
                # Now in message request state, proceed to accept below
                pass
            else:
                return "Failed to delete chat to revert to message request."
        else:
            # Deleted successfully, now removal_stage should be set and messages wiped
            removal_stage = "messageRequest"  # expected after delete
            messages = []
    
    # Now accept the message request (clear removal_stage)
    accept_resp = api.post(f"/api/conversations/{TARGET_CONVO_ID}/accept")
    if not accept_resp.ok:
        # Possibly already accepted by concurrent process, re-check state
        resp = api.get(f"/api/conversations/{TARGET_CONVO_ID}")
        if not resp.ok:
            return "Failed to fetch conversation after accept attempt."
        convo = resp.body
        removal_stage = convo.get("removal_stage")
        resp_msgs = api.get(f"/api/conversations/{TARGET_CONVO_ID}/messages")
        if not resp_msgs.ok:
            return "Failed to fetch messages after accept attempt."
        messages = resp_msgs.body if isinstance(resp_msgs.body, list) else []
        if not removal_stage and len(messages) == 0:
            return "Message request from Antje Bast accepted."
        else:
            return "Failed to accept the message request."
    else:
        # Accepted successfully
        # Confirm state again
        resp = api.get(f"/api/conversations/{TARGET_CONVO_ID}")
        if not resp.ok:
            return "Failed to fetch conversation after accept."
        convo = resp.body
        removal_stage = convo.get("removal_stage")
        resp_msgs = api.get(f"/api/conversations/{TARGET_CONVO_ID}/messages")
        if not resp_msgs.ok:
            return "Failed to fetch messages after accept."
        messages = resp_msgs.body if isinstance(resp_msgs.body, list) else []
        if not removal_stage and len(messages) == 0:
            return "Message request from Antje Bast accepted."
        else:
            return "Accept succeeded but state not as expected."

if __name__ == "__main__":
    run(solve)
