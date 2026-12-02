"""Polls and events inside a conversation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from whatsapp_mcp import client
from whatsapp_mcp.client import seg
from whatsapp_mcp.tools._helpers import find_message, message_view, require_text, rw

# The event dialog collects wall-clock times in the app's display timezone
# (IST) and stamps +05:30 on the wire; a time given without an offset is
# treated the same way.
APP_TZ = timezone(timedelta(hours=5, minutes=30))


def _event_time(value: Optional[str], name: str) -> Optional[str]:
    if value is None or not str(value).strip():
        return None
    raw = str(value).strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ToolError(
            f"'{name}' must be an ISO 8601 date-time such as '2026-09-01T18:30' or "
            f"'2026-09-01T18:30:00+05:30' (got '{raw}')."
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=APP_TZ)
    return parsed.isoformat()


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=rw("Create Poll", destructive=False))
    async def create_poll(
        chat_id: str, question: str, options: list[str], allow_multiple: bool = False
    ) -> dict[str, Any]:
        """Send a poll into a chat.

        `question` is required (max 300 characters). `options` needs 2 to 12
        non-empty answers of at most 100 characters each. `allow_multiple=true`
        lets people pick several answers; the default is single choice. The
        result lists each option's id and idx for use with vote_on_poll.
        """
        q = require_text(question, "question", max_length=300)
        cleaned = [o.strip() for o in (options or []) if o and o.strip()]
        if len(cleaned) < 2:
            raise ToolError("'options' needs at least 2 non-empty answers.")
        if len(cleaned) > 12:
            raise ToolError(f"'options' allows at most 12 answers (got {len(cleaned)}).")
        too_long = [o for o in cleaned if len(o) > 100]
        if too_long:
            raise ToolError("Each poll option must be at most 100 characters.")
        message = await client.post(
            f"/v1/chats/{seg(chat_id, 'Chat')}/polls",
            {"question": q, "options": cleaned, "allow_multiple": allow_multiple},
        )
        return message_view(message)

    @mcp.tool(annotations=rw("Vote on Poll", destructive=True))
    async def vote_on_poll(
        message_id: str,
        option_idx: Optional[int] = None,
        option_text: Optional[str] = None,
        option_id: Optional[str] = None,
        selected: bool = True,
    ) -> dict[str, Any]:
        """Cast or withdraw the signed-in user's vote on one option of a poll message.

        Identify the option by exactly one of `option_idx` (0-based position),
        `option_text` (exact answer text, case-insensitive) or `option_id`.
        `selected=true` (default) makes sure the option is voted for;
        `selected=false` withdraws the vote. On a single-choice poll, voting
        for an option moves the vote away from any other option; on a
        multiple-choice poll each option is independent. Returns the poll with
        vote counts.
        """
        given = [v for v in (option_idx, option_text, option_id) if v is not None]
        if len(given) != 1:
            raise ToolError(
                "Pass exactly one of 'option_idx', 'option_text' or 'option_id' to choose the option."
            )
        message = await find_message(message_id)
        poll = message.get("poll")
        if not poll:
            raise ToolError(f"Message '{message_id}' is not a poll.")
        options = poll.get("options", [])
        target = None
        if option_idx is not None:
            target = next((o for o in options if o.get("idx") == option_idx), None)
        elif option_id is not None:
            target = next((o for o in options if o.get("id") == option_id), None)
        else:
            wanted = (option_text or "").strip().lower()
            target = next((o for o in options if (o.get("text") or "").strip().lower() == wanted), None)
        if target is None:
            listing = ", ".join(f"{o.get('idx')}: {o.get('text')!r}" for o in options)
            raise ToolError(f"No such option on this poll. Options are: {listing}.")

        me = await client.get("/v1/users/me")
        already = me.get("jid") in (target.get("voter_jids") or [])
        if already == selected:
            current = poll
        else:
            current = await client.post(
                f"/v1/messages/{seg(message_id, 'Message')}/poll-vote", {"option_idx": target["idx"]}
            )
        return {
            "message_id": message_id,
            "option_id": target.get("id"),
            "option_idx": target.get("idx"),
            "selected": selected,
            "changed": already != selected,
            "poll": {
                "question": current.get("question"),
                "allow_multiple": current.get("allow_multiple"),
                "options": [
                    {k: o.get(k) for k in ("id", "idx", "text", "vote_count", "voter_jids")}
                    for o in current.get("options", [])
                ],
            },
        }

    @mcp.tool(annotations=rw("Create Event", destructive=False))
    async def create_event(
        chat_id: str,
        name: str,
        starts_at: str,
        ends_at: Optional[str] = None,
        description: Optional[str] = None,
        location: Optional[str] = None,
        call_link: bool = False,
        call_type: Optional[Literal["voice", "video"]] = None,
        require_approval: bool = False,
    ) -> dict[str, Any]:
        """Send an event (calendar invite) into a chat.

        `name` is required (max 255 characters). `starts_at` is required and
        `ends_at` optional: ISO 8601 date-times such as '2026-09-01T18:30'. A
        time without a UTC offset is read as India Standard Time (+05:30), the
        timezone the app's event dialog uses; include an offset to be explicit.
        `description` (max 1500) and `location` (max 255) are optional.
        `call_link=true` attaches a WhatsApp call link; then `call_type` is
        'voice' or 'video' (default 'video') and `require_approval` can be
        turned on. Without a call link those two are ignored.
        """
        payload = _event_payload(
            name=require_text(name, "name", max_length=255),
            starts_at=_event_time(starts_at, "starts_at"),
            ends_at=_event_time(ends_at, "ends_at"),
            description=description,
            location=location,
            call_link=call_link,
            call_type=call_type,
            require_approval=require_approval,
        )
        message = await client.post(f"/v1/chats/{seg(chat_id, 'Chat')}/events", payload)
        return message_view(message)

    @mcp.tool(annotations=rw("Update Event", destructive=True))
    async def update_event(
        message_id: str,
        name: Optional[str] = None,
        starts_at: Optional[str] = None,
        ends_at: Optional[str] = None,
        clear_end: bool = False,
        description: Optional[str] = None,
        location: Optional[str] = None,
        call_link: Optional[bool] = None,
        call_type: Optional[Literal["voice", "video"]] = None,
        require_approval: Optional[bool] = None,
    ) -> dict[str, Any]:
        """Edit an existing event message. Only the arguments you pass change.

        `message_id` is the id of the event message. Date-times follow the same
        rule as create_event (no offset = India Standard Time). Pass an empty
        string for `description` or `location` to clear it, and
        `clear_end=true` to remove the end time. The message is marked as
        edited.
        """
        message = await find_message(message_id)
        event = message.get("event")
        if not event:
            raise ToolError(f"Message '{message_id}' is not an event.")
        if event.get("is_cancelled"):
            raise ToolError("This event has been cancelled and can no longer be edited.")
        link = event.get("call_link") if call_link is None else call_link
        payload = _event_payload(
            name=require_text(name, "name", max_length=255) if name is not None else event["name"],
            starts_at=_event_time(starts_at, "starts_at") or event["starts_at"],
            ends_at=None if clear_end else (_event_time(ends_at, "ends_at") or event.get("ends_at")),
            description=event.get("description") if description is None else description,
            location=event.get("location") if location is None else location,
            call_link=bool(link),
            call_type=call_type or event.get("call_type"),
            require_approval=(
                bool(event.get("require_approval")) if require_approval is None else require_approval
            ),
        )
        updated = await client.patch(f"/v1/events/{seg(message_id, 'Message')}", payload)
        return {"message_id": message_id, "event": updated}

    @mcp.tool(annotations=rw("Cancel Event", destructive=True))
    async def cancel_event(message_id: str) -> dict[str, Any]:
        """Cancel a scheduled event. The event stays in the chat marked as cancelled.

        A 'You cancelled <name>' notice is added to the conversation. This
        cannot be undone.
        """
        message = await find_message(message_id)
        if not message.get("event"):
            raise ToolError(f"Message '{message_id}' is not an event.")
        updated = await client.post(f"/v1/events/{seg(message_id, 'Message')}/cancel")
        return {"message_id": message_id, "event": updated}


def _event_payload(
    *,
    name: str,
    starts_at: Optional[str],
    ends_at: Optional[str],
    description: Optional[str],
    location: Optional[str],
    call_link: bool,
    call_type: Optional[str],
    require_approval: bool,
) -> dict[str, Any]:
    """Build the body the event dialog sends (same normalisation as the UI)."""
    if not starts_at:
        raise ToolError("'starts_at' is required.")
    desc = (description or "").strip()
    loc = (location or "").strip()
    if len(desc) > 1500:
        raise ToolError("'description' must be at most 1500 characters.")
    if len(loc) > 255:
        raise ToolError("'location' must be at most 255 characters.")
    return {
        "name": name,
        "description": desc or None,
        "starts_at": starts_at,
        "ends_at": ends_at,
        "location": loc or None,
        "call_link": call_link,
        "call_type": (call_type or "video") if call_link else None,
        "require_approval": bool(require_approval) if call_link else False,
    }
