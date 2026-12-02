"""In-meeting chat and the host's "Host tools" switches.

Chat goes through ``/api/v1/meetings/{id}/messages``; host tools through
``PATCH /api/v1/meetings/{id}/host-tools`` — the calls the meeting room page makes.
"""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from zoom_mcp import client
from zoom_mcp.superset_tools._common import (
    additive,
    fail,
    in_room,
    list_participants,
    meeting_number,
    mutating,
    ro,
    run,
    self_participant,
)

_MAX_BODY = 2000


def _body(text: str) -> str:
    trimmed = text.strip()
    if not trimmed:
        raise fail("body cannot be empty: type the message text.")
    if len(trimmed) > _MAX_BODY:
        raise fail(f"body is too long ({len(trimmed)} characters); the limit is {_MAX_BODY}.")
    return trimmed


def _own_message(number: str, message_id: int) -> dict[str, Any]:
    """The message, verified to be one the signed-in user sent (the UI only offers
    Edit/Delete on your own messages; the backend itself does not check)."""
    mine = self_participant(number, active_only=False)
    messages = client.get(f"/api/v1/meetings/{number}/messages") or []
    message = next((m for m in messages if m.get("id") == message_id), None)
    if message is None:
        raise fail(
            f"message_id {message_id} is not a chat message of meeting {number}. "
            "Use list_chat_messages to get valid message ids."
        )
    if message.get("sender_participant_id") != mine["id"]:
        raise fail(
            f"Message {message_id} was sent by {message.get('sender_name')!r}; you can only edit "
            "or delete your own messages."
        )
    return message


def register_chat_tools(mcp: FastMCP) -> None:
    """Register chat and host-tools tools."""

    @mcp.tool(
        name="list_chat_messages",
        description=(
            "List a meeting's chat messages in the order they were sent: id, sender_name, "
            "sender_participant_id, recipient ('Everyone' or a participant's display name), "
            "body, sent_at, parent_id (set on replies), edited_at, deleted_at (deleted messages "
            "keep their row but return an empty body). 'my_participant_id' tells you which "
            "messages are yours."
        ),
        structured_output=True,
        annotations=ro("List Chat Messages"),
    )
    async def list_chat_messages(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            messages = client.get(f"/api/v1/meetings/{number}/messages") or []
            me = client.get("/api/v1/users/me")
            mine = next((p["id"] for p in list_participants(number) if p.get("user_id") == me["id"]), None)
            return {"meeting_id": number, "my_participant_id": mine, "total": len(messages), "messages": messages}

        return await run(_run)

    @mcp.tool(
        name="send_chat_message",
        description=(
            "Send a chat message in a meeting you have joined. recipient is 'Everyone' (default) "
            "or the display name of a participant currently in the meeting for a direct message. "
            "body is trimmed, must not be empty and may be at most 2000 characters. Refused if "
            "you are not in the meeting, or if the host disabled chat and you are not host / "
            "co-host."
        ),
        structured_output=True,
        annotations=additive("Send Chat Message"),
    )
    async def send_chat_message(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        body: Annotated[str, Field(description="Message text (1-2000 characters).")],
        recipient: Annotated[str, Field(description="'Everyone' or a participant's display name.")] = "Everyone",
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            text = _body(body)
            to = recipient.strip() or "Everyone"
            if to.lower() == "everyone":
                to = "Everyone"
            else:
                names = [p["display_name"] for p in list_participants(number) if p.get("status") == "in_meeting"]
                match = [n for n in names if n.lower() == to.lower()]
                if not match:
                    raise fail(
                        f"recipient {recipient!r} is not a participant currently in the meeting. "
                        f"Use 'Everyone' or one of: {', '.join(names) or '(nobody)'}."
                    )
                to = match[0]
            return in_room(number, lambda: client.post(f"/api/v1/meetings/{number}/messages", {"body": text, "recipient": to}))

        return await run(_run)

    @mcp.tool(
        name="reply_to_chat_message",
        description=(
            "Reply in a thread to an existing chat message of a meeting you have joined. "
            "parent_message_id is the id of the message being replied to (from "
            "list_chat_messages). body is trimmed, non-empty, at most 2000 characters. The reply "
            "is stored with parent_id set and is visible to everyone."
        ),
        structured_output=True,
        annotations=additive("Reply To Chat Message"),
    )
    async def reply_to_chat_message(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        parent_message_id: Annotated[int, Field(description="Id of the message to reply to.")],
        body: Annotated[str, Field(description="Reply text (1-2000 characters).")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            text = _body(body)
            return in_room(number, lambda: client.post(
                f"/api/v1/meetings/{number}/messages",
                {"body": text, "recipient": "Everyone", "parent_id": parent_message_id},
                not_found=(
                    f"parent_message_id {parent_message_id} is not a chat message of meeting "
                    f"{number}. Use list_chat_messages to get valid message ids."
                ),
            ))

        return await run(_run)

    @mcp.tool(
        name="edit_chat_message",
        description=(
            "Edit the text of a chat message you sent earlier. Only your own messages can be "
            "edited, and not after they were deleted. body is trimmed, non-empty, at most 2000 "
            "characters; the message gets an edited_at timestamp."
        ),
        structured_output=True,
        annotations=mutating("Edit Chat Message"),
    )
    async def edit_chat_message(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        message_id: Annotated[int, Field(description="Id of your message (from list_chat_messages).")],
        body: Annotated[str, Field(description="New message text (1-2000 characters).")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            text = _body(body)
            message = _own_message(number, message_id)
            if message.get("deleted_at"):
                raise fail(f"Message {message_id} was deleted and can no longer be edited.")
            return client.patch(f"/api/v1/meetings/{number}/messages/{message_id}", {"body": text})

        return await run(_run)

    @mcp.tool(
        name="delete_chat_message",
        description=(
            "Delete a chat message you sent earlier. Only your own messages can be deleted. This "
            "is a soft delete: the row stays with deleted_at set and others see 'deleted a "
            "message'."
        ),
        structured_output=True,
        annotations=mutating("Delete Chat Message"),
    )
    async def delete_chat_message(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        message_id: Annotated[int, Field(description="Id of your message (from list_chat_messages).")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            _own_message(number, message_id)
            return client.delete(f"/api/v1/meetings/{number}/messages/{message_id}")

        return await run(_run)

    @mcp.tool(
        name="get_host_tools",
        description=(
            "Read a meeting's live Host tools switches: lock_meeting, waiting_room, "
            "hide_profile_pictures, allow_share_screen, allow_chat, allow_rename, allow_unmute, "
            "allow_start_video, allow_share_whiteboards, allow_request_cloud_recording. Host or "
            "co-host only."
        ),
        structured_output=True,
        annotations=ro("Get Host Tools"),
    )
    async def get_host_tools(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            return {"meeting_id": number, **_host_tools_view(client.get(f"/api/v1/meetings/{number}/host-tools"))}

        return await run(_run)

    @mcp.tool(
        name="update_host_tools",
        description=(
            "Switch a meeting's Host tools on or off (host or co-host only). Pass only the "
            "switches to change: lock_meeting (true stops new participants joining), "
            "waiting_room (in-meeting waiting room), hide_profile_pictures, allow_share_screen, "
            "allow_chat, allow_rename (participants renaming themselves), allow_unmute "
            "(participants unmuting themselves), allow_start_video, allow_share_whiteboards, "
            "allow_request_cloud_recording. Returns all ten switches after the change."
        ),
        structured_output=True,
        annotations=mutating("Update Host Tools"),
    )
    async def update_host_tools(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        lock_meeting: Annotated[bool | None, Field(description="Lock (true) or unlock (false) the meeting.")] = None,
        waiting_room: Annotated[bool | None, Field(description="Enable / disable the in-meeting waiting room.")] = None,
        hide_profile_pictures: Annotated[bool | None, Field(description="Hide (true) or show (false) profile pictures.")] = None,
        allow_share_screen: Annotated[bool | None, Field(description="Let participants share their screen.")] = None,
        allow_chat: Annotated[bool | None, Field(description="Let participants use the chat.")] = None,
        allow_rename: Annotated[bool | None, Field(description="Let participants rename themselves.")] = None,
        allow_unmute: Annotated[bool | None, Field(description="Let participants unmute themselves.")] = None,
        allow_start_video: Annotated[bool | None, Field(description="Let participants start their video.")] = None,
        allow_share_whiteboards: Annotated[bool | None, Field(description="Let participants share whiteboards.")] = None,
        allow_request_cloud_recording: Annotated[bool | None, Field(description="Let participants request cloud recording.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            wanted = {
                "lockMeeting": lock_meeting,
                "waitingRoom": waiting_room,
                "hideProfilePictures": hide_profile_pictures,
                "allowShareScreen": allow_share_screen,
                "allowChat": allow_chat,
                "allowRenameThemselves": allow_rename,
                "allowUnmuteThemselves": allow_unmute,
                "allowStartVideo": allow_start_video,
                "allowShareWhiteboards": allow_share_whiteboards,
                "allowRequestCloudRecording": allow_request_cloud_recording,
            }
            body = {key: value for key, value in wanted.items() if value is not None}
            if not body:
                raise fail("Nothing to change: pass at least one host-tools switch.")
            updated = client.patch(f"/api/v1/meetings/{number}/host-tools", body)
            return {"meeting_id": number, **_host_tools_view(updated)}

        return await run(_run)


def _host_tools_view(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "lock_meeting": raw.get("lockMeeting"),
        "waiting_room": raw.get("waitingRoom"),
        "hide_profile_pictures": raw.get("hideProfilePictures"),
        "allow_share_screen": raw.get("allowShareScreen"),
        "allow_chat": raw.get("allowChat"),
        "allow_rename": raw.get("allowRenameThemselves"),
        "allow_unmute": raw.get("allowUnmuteThemselves"),
        "allow_start_video": raw.get("allowStartVideo"),
        "allow_share_whiteboards": raw.get("allowShareWhiteboards"),
        "allow_request_cloud_recording": raw.get("allowRequestCloudRecording"),
    }
