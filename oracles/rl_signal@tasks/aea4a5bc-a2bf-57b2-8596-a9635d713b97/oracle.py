from oracle_api import run
import json

def solve(api) -> str:
    """
    Open the 'Weekend Trip 🗔' group chat (id 'g-trip').
    Wait for Claire Rose's message suggesting poll options.
    Create a poll message with question "Which weekend works best?"
    and exactly the two options Claire suggests.
    If such a poll already exists, do nothing.
    """
    conversation_id = "g-trip"
    claire_author_id = "u-p21"
    target_question = "Which weekend works best?"
    # Claire's exact message body with options (normalized)
    claire_msg_body = "Let's do a poll: options could be 'Friday to Sunday' and 'Saturday to Monday'!"
    claire_options = ["Friday to Sunday", "Saturday to Monday"]

    # Helper to normalize text for comparison
    def norm(text):
        return (text or "").strip().lower()

    # Step 1: Wait for Claire's message suggesting poll options
    # We expect it to appear after the first call (task event)
    # Poll creation depends on this message existing and visible
    for _ in range(25):
        resp = api.get(f"/api/conversations/{conversation_id}/messages")
        if not resp.ok:
            return "Failed to fetch messages."
        messages = resp.body or []
        claire_msg = None
        for m in messages:
            if (
                m.get("author_id") == claire_author_id
                and norm(m.get("body")) == norm(claire_msg_body)
                and m.get("conversation_id") == conversation_id
            ):
                claire_msg = m
                break
        if claire_msg:
            break
    else:
        return "Claire's suggestion message not found."

    # Step 2: Check if poll with target question and exact options already exists
    for m in messages:
        if m.get("conversation_id") == conversation_id and m.get("poll"):
            poll = m.get("poll")
            if isinstance(poll, str):
                try:
                    poll = json.loads(poll)
                except Exception:
                    continue
            if not isinstance(poll, dict):
                continue
            if norm(poll.get("question")) == norm(target_question):
                opts = poll.get("options")
                if isinstance(opts, list) and opts == claire_options:
                    return "Poll already created."

    # Step 3: Send the poll message with Claire's options
    body = {
        "poll": {
            "question": target_question,
            "options": claire_options,
            "allow_multiple": False,
        }
    }
    resp = api.post(f"/api/conversations/{conversation_id}/messages", body=body)
    if not resp.ok:
        # Possibly poll already created meanwhile, re-check once
        resp2 = api.get(f"/api/conversations/{conversation_id}/messages")
        if resp2.ok:
            messages2 = resp2.body or []
            for m in messages2:
                if m.get("conversation_id") == conversation_id and m.get("poll"):
                    poll = m.get("poll")
                    if isinstance(poll, str):
                        try:
                            poll = json.loads(poll)
                        except Exception:
                            continue
                    if not isinstance(poll, dict):
                        continue
                    if norm(poll.get("question")) == norm(target_question):
                        opts = poll.get("options")
                        if isinstance(opts, list) and opts == claire_options:
                            return "Poll already created."
        return "Failed to send poll message."

    return "Poll created."

if __name__ == "__main__":
    run(solve)
