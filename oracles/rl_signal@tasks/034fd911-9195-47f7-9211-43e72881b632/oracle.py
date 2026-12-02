"""Send a quote-reply to Naomi Li's first message in the convo-u-p01 conversation.

The program:
- Checks if the reply already exists to avoid duplicates.
- Sends a message quoting the target message with the required text.
- Uses the conversation and message IDs given by the task.
"""

from oracle_api import run

TARGET_CONVERSATION_ID = "convo-u-p01"
TARGET_QUOTED_MESSAGE_ID = "convo-u-p01-0000"
REPLY_BODY = "Good morning! Big day ahead ☀️"
CURRENT_USER_ID = "me-0001"


def solve(api) -> str:
    # Check if the reply already exists to avoid duplicates
    resp = api.get(f"/api/conversations/{TARGET_CONVERSATION_ID}/messages", query={"limit": 200})
    if not resp.ok:
        return "Failed to fetch messages."
    messages = resp.body or []
    for m in messages:
        if (
            m.get("author_id") == CURRENT_USER_ID
            and m.get("quote_message_id") == TARGET_QUOTED_MESSAGE_ID
            and m.get("body") == REPLY_BODY
        ):
            return "Reply already sent."

    # Send the quote-reply message
    post_body = {
        "body": REPLY_BODY,
        "quote_message_id": TARGET_QUOTED_MESSAGE_ID,
    }
    send_resp = api.post(f"/api/conversations/{TARGET_CONVERSATION_ID}/messages", body=post_body)
    if not send_resp.ok:
        return "Failed to send reply."

    return "Reply sent."


if __name__ == "__main__":
    run(solve)
