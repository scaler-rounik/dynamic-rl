from oracle_api import run

def solve(api) -> str:
    """
    Open the 'Weekend Trip 🗔' group chat and create a poll message with the question
    'Which weekend works best?' and options 'This weekend' and 'Next weekend'.
    If such a poll already exists in the conversation, do nothing.
    """
    conversation_id = "g-trip"
    question = "Which weekend works best?"
    options = ["This weekend", "Next weekend"]

    # Fetch messages in the conversation to check if poll already exists
    resp = api.get(f"/api/conversations/{conversation_id}/messages")
    if not resp.ok:
        return "Failed to fetch messages."

    messages = resp.body or []
    for m in messages:
        poll = m.get("poll")
        if poll:
            # poll can be dict or JSON string, normalize to dict
            if isinstance(poll, str):
                try:
                    import json
                    poll = json.loads(poll)
                except Exception:
                    poll = None
            if isinstance(poll, dict):
                if poll.get("question", "").strip() == question:
                    # Poll already exists, do nothing
                    return "Poll already created."

    # Send the poll message
    body = {
        "poll": {
            "question": question,
            "options": options,
            "allow_multiple": False,
        }
    }
    resp = api.post(f"/api/conversations/{conversation_id}/messages", body=body)
    if not resp.ok:
        return "Failed to send poll message."

    return "Poll created."

if __name__ == "__main__":
    run(solve)
