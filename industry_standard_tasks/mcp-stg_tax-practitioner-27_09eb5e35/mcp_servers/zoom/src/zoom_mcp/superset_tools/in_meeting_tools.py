"""In-meeting tools: start / join / leave / end, self controls, host participant management,
non-verbal feedback and emoji reactions.

All calls act as the signed-in user — the backend takes the actor from its own session, no
tool input can name another one — through the routes the meeting room page uses
(``/api/v1/meetings/{meeting_id}/…``). Those routes only accept the 11-digit meeting number, so
each tool resolves the meeting reference first.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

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
    public_meeting,
    require_participant,
    resolve_meeting,
    ro,
    run,
    self_participant,
)
from zoom_mcp.superset_tools.lookup_tools import NONVERBAL_FEEDBACK, REACTION_EMOJIS

NvfStatus = Literal[
    "hand", "yes", "no", "slower", "faster", "coffee", "brb",
    "raise_hand", "slow_down", "speed_up", "away", "be_right_back",
    "none",
]
_NVF_ALIASES = {
    "raise_hand": "hand",
    "slow_down": "slower",
    "speed_up": "faster",
    "away": "coffee",
    "be_right_back": "brb",
}
_ALLOWED_EMOJIS = {e["emoji"] for e in REACTION_EMOJIS}
# The heart button sends U+2764 U+FE0F; accept the bare heart too and normalise it.
_EMOJI_ALIASES = {"❤": "❤️"}
_EMOJI_BY_LABEL = {
    "clap": "\U0001F44F",
    "thumbs up": "\U0001F44D",
    "thumbs_up": "\U0001F44D",
    "joy": "\U0001F602",
    "open mouth": "\U0001F62E",
    "surprised": "\U0001F62E",
    "heart": "❤️",
    "tada": "\U0001F389",
    "celebrate": "\U0001F389",
}


def _state_body(
    mic_on: bool | None, video_on: bool | None, pinned: bool | None, display_name: str | None
) -> dict[str, Any]:
    body: dict[str, Any] = {}
    if mic_on is not None:
        body["mic_on"] = mic_on
    if video_on is not None:
        body["video_on"] = video_on
    if pinned is not None:
        body["pinned"] = pinned
    if display_name is not None:
        name = display_name.strip()
        if not name:
            raise fail("display_name cannot be empty.")
        if len(name) > 255:
            raise fail("display_name is too long (maximum 255 characters).")
        body["display_name"] = name
    if not body:
        raise fail("Nothing to change: pass at least one of mic_on, video_on, pinned, display_name.")
    return body


def register_in_meeting_tools(mcp: FastMCP) -> None:
    """Register meeting-room tools."""

    @mcp.tool(
        name="start_instant_meeting",
        description=(
            "Start a new instant meeting right now ('Host a meeting' on the home page). The app "
            "creates a started meeting titled \"<your first name>'s Personal Meeting Room\" with a "
            "generated meeting id and passcode, adds three simulated participants and seeds the "
            "chat. With join=true (default, what the UI does when the room opens) you also enter "
            "the room as host, which the other in-meeting tools require. Returns the meeting's "
            "11-digit meeting_id, row_id, passcode and, when joined, your participant."
        ),
        structured_output=True,
        annotations=additive("Start Instant Meeting"),
    )
    async def start_instant_meeting(
        join: Annotated[bool, Field(description="Also enter the meeting room as host.")] = True,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            created = client.post("/api/v1/meetings/instant")
            number = str(created["meeting_id"])
            participant = client.post(f"/api/v1/meetings/{number}/join") if join else None
            rows = [participant] if participant else list_participants(number)
            info = public_meeting(resolve_meeting(number), rows)
            return {**info, "passcode": created.get("passcode"), "join_url": created.get("join_url"), "host_url": created.get("host_url"), "my_participant": participant}

        return await run(_run)

    @mcp.tool(
        name="join_meeting",
        description=(
            "Enter a meeting room as the signed-in user ('Start' on one of your meetings, or "
            "joining one you are invited to). Creates or re-activates your participant with "
            "status 'in_meeting', microphone and camera off. When you are the host of a scheduled "
            "meeting this also starts it and brings its invitees into the room "
            "as simulated participants. Rejected if the meeting has ended and you are not the "
            "host, if you are not invited, if it is locked, or if you were removed from it."
        ),
        structured_output=True,
        annotations=mutating("Join Meeting"),
    )
    async def join_meeting(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            participant = client.post(f"/api/v1/meetings/{number}/join")
            return {"meeting": public_meeting(resolve_meeting(number), [participant]), "my_participant": participant}

        return await run(_run)

    @mcp.tool(
        name="leave_meeting",
        description=(
            "Leave a meeting you have joined ('Leave Meeting'). Your participant gets status "
            "'left' with a leave_time and microphone/camera off. If nobody else is still in the "
            "meeting it becomes 'ended'. Use end_meeting instead to end it for everyone."
        ),
        structured_output=True,
        annotations=mutating("Leave Meeting"),
    )
    async def leave_meeting(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            mine = self_participant(number, active_only=False)
            client.post(f"/api/v1/meetings/{number}/leave")
            after = next((p for p in list_participants(number) if p["id"] == mine["id"]), mine)
            return {"meeting": public_meeting(resolve_meeting(number), [after]), "my_participant": after}

        return await run(_run)

    @mcp.tool(
        name="end_meeting",
        description=(
            "End a meeting for all participants ('End Meeting for All'). Host only. Every "
            "participant still in the meeting is set to 'left' and the meeting status becomes "
            "'ended'."
        ),
        structured_output=True,
        annotations=mutating("End Meeting For All"),
    )
    async def end_meeting(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            client.post(f"/api/v1/meetings/{number}/end")
            rows = list_participants(number)
            return {
                "ended": True,
                "meeting": public_meeting(resolve_meeting(number), rows),
                "participants_still_in_meeting": sum(1 for p in rows if p.get("status") == "in_meeting"),
            }

        return await run(_run)

    @mcp.tool(
        name="list_meeting_participants",
        description=(
            "List everyone who is or was in a meeting room: participant id (needed by the host "
            "tools and breakout tools), user_id, display_name, role ('host' | 'co-host' | "
            "'attendee'), status ('in_meeting' | 'left' | 'removed'), mic_on, video_on, pinned, "
            "nvf_status, join/leave times. 'my_participant_id' is your own row, if you joined. "
            "Inside a participant row 'meeting_id' is the meeting's numeric row id (also returned "
            "as 'row_id'); the top-level 'meeting_id' is the 11-digit number the tools take."
        ),
        structured_output=True,
        annotations=ro("List Meeting Participants"),
    )
    async def list_meeting_participants(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            rows = list_participants(number)
            me = client.get("/api/v1/users/me")
            mine = next((p["id"] for p in rows if p.get("user_id") == me["id"]), None)
            host_state = client.get(f"/api/v1/meetings/{number}/host-state")
            return {
                "meeting_id": number,
                "row_id": rows[0].get("meeting_id") if rows else None,
                "host_user_id": host_state.get("host_id"),
                "original_host_user_id": host_state.get("original_host_id"),
                "my_user_id": me["id"],
                "my_participant_id": mine,
                "total": len(rows),
                "participants": rows,
            }

        return await run(_run)

    @mcp.tool(
        name="update_my_meeting_state",
        description=(
            "Change your own state in a meeting you have joined: mic_on (false = mute, true = "
            "unmute), video_on (start / stop your camera), pinned (pin / unpin your own video "
            "tile), display_name (rename yourself; 1-255 characters). Pass only what should "
            "change. As a non-host you are refused when the host has disabled unmuting, starting "
            "video or renaming."
        ),
        structured_output=True,
        annotations=mutating("Update My Meeting State"),
    )
    async def update_my_meeting_state(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        mic_on: Annotated[bool | None, Field(description="Microphone on (true) or muted (false).")] = None,
        video_on: Annotated[bool | None, Field(description="Camera on (true) or off (false).")] = None,
        pinned: Annotated[bool | None, Field(description="Pin (true) or unpin (false) your tile.")] = None,
        display_name: Annotated[str | None, Field(description="Your new display name in this meeting.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            body = _state_body(mic_on, video_on, pinned, display_name)
            return in_room(number, lambda: client.patch(
                f"/api/v1/meetings/{number}/participant/state",
                body,
                not_found=f"You have not joined meeting {number}. Call join_meeting first.",
            ))

        return await run(_run)

    @mcp.tool(
        name="mute_all_participants",
        description=(
            "Mute everyone currently in the meeting at once ('Mute All'). Host only. Sets mic_on "
            "to false for every participant with status 'in_meeting', including you."
        ),
        structured_output=True,
        annotations=mutating("Mute All Participants"),
    )
    async def mute_all_participants(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            rows = client.post(f"/api/v1/meetings/{number}/mute-all")
            return {"meeting_id": number, "participants": rows}

        return await run(_run)

    @mcp.tool(
        name="update_participant_state",
        description=(
            "Change ANOTHER participant's state in a meeting: mic_on=false mutes them, pinned "
            "pins / unpins their video tile, display_name renames them (1-255 characters), "
            "video_on=false stops their video. Muting, video and renaming are host only; pinning "
            "is allowed for anyone. participant_id comes from list_meeting_participants and the "
            "participant must currently be in the meeting."
        ),
        structured_output=True,
        annotations=mutating("Update Participant State"),
    )
    async def update_participant_state(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        participant_id: Annotated[int, Field(description="Participant id from list_meeting_participants.")],
        mic_on: Annotated[bool | None, Field(description="false mutes the participant.")] = None,
        video_on: Annotated[bool | None, Field(description="false stops the participant's video.")] = None,
        pinned: Annotated[bool | None, Field(description="Pin (true) or unpin (false) their tile.")] = None,
        display_name: Annotated[str | None, Field(description="New display name for the participant.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            body = _state_body(mic_on, video_on, pinned, display_name)
            require_participant(number, participant_id)
            return client.patch(f"/api/v1/meetings/{number}/participants/{participant_id}/state", body)

        return await run(_run)

    @mcp.tool(
        name="remove_participant",
        description=(
            "Remove a participant from a meeting ('Remove'). Host or co-host only. The "
            "participant's status becomes 'removed' (they cannot rejoin), their mic and camera "
            "are turned off and any breakout-room assignment is dropped. You cannot remove "
            "yourself, the host or a co-host, or someone who already left."
        ),
        structured_output=True,
        annotations=mutating("Remove Participant"),
    )
    async def remove_participant(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        participant_id: Annotated[int, Field(description="Participant id from list_meeting_participants.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            require_participant(number, participant_id)
            client.post(f"/api/v1/meetings/{number}/participants/{participant_id}/remove")
            return {"removed": True, "participant": require_participant(number, participant_id)}

        return await run(_run)

    @mcp.tool(
        name="make_participant_host",
        description=(
            "Hand the host role to another participant ('Make Host'). Host only. The target "
            "becomes 'host', you become 'attendee', and the meeting's host changes to them; as "
            "the original host you can take it back with reclaim_host. The target must be in the "
            "meeting and be a real user (have a user_id)."
        ),
        structured_output=True,
        annotations=mutating("Make Participant Host"),
    )
    async def make_participant_host(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        participant_id: Annotated[int, Field(description="Participant id from list_meeting_participants.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            require_participant(number, participant_id)
            rows = client.post(f"/api/v1/meetings/{number}/participants/{participant_id}/make-host")
            return {"meeting": public_meeting(resolve_meeting(number), rows), "participants": rows}

        return await run(_run)

    @mcp.tool(
        name="make_participant_co_host",
        description=(
            "Promote a participant to co-host ('Make Co-Host'). Host only. Co-hosts can use the "
            "host tools and remove attendees. The target must be in the meeting and must not be "
            "you or the host."
        ),
        structured_output=True,
        annotations=mutating("Make Participant Co-Host"),
    )
    async def make_participant_co_host(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        participant_id: Annotated[int, Field(description="Participant id from list_meeting_participants.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            require_participant(number, participant_id)
            return client.post(f"/api/v1/meetings/{number}/participants/{participant_id}/make-co-host")

        return await run(_run)

    @mcp.tool(
        name="withdraw_co_host",
        description=(
            "Take the co-host role away from a participant ('Withdraw Co-Host Permission'), "
            "turning them back into an attendee. Host only; the target must currently be a "
            "co-host."
        ),
        structured_output=True,
        annotations=mutating("Withdraw Co-Host"),
    )
    async def withdraw_co_host(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        participant_id: Annotated[int, Field(description="Participant id from list_meeting_participants.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            require_participant(number, participant_id)
            return client.post(f"/api/v1/meetings/{number}/participants/{participant_id}/withdraw-co-host")

        return await run(_run)

    @mcp.tool(
        name="reclaim_host",
        description=(
            "Take the host role back after it was handed to someone else ('Reclaim Host'). Only "
            "the meeting's original host can do this, and only while they are in the meeting. You "
            "become 'host' again and the current host becomes 'attendee'."
        ),
        structured_output=True,
        annotations=mutating("Reclaim Host Role"),
    )
    async def reclaim_host(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            rows = client.post(f"/api/v1/meetings/{number}/reclaim-host")
            return {"meeting": public_meeting(resolve_meeting(number), rows), "participants": rows}

        return await run(_run)

    @mcp.tool(
        name="set_nonverbal_feedback",
        description=(
            "Set or clear your non-verbal feedback indicator in a meeting you have joined. "
            "status: 'hand' (Raise Hand), 'yes', 'no', 'slower' (Slow down), 'faster' (Speed up), "
            "'coffee' (I'm away), 'brb' (Be right back) — the aliases raise_hand, slow_down, "
            "speed_up, away and be_right_back are accepted — or 'none' to clear it. The indicator "
            "stays until changed or cleared."
        ),
        structured_output=True,
        annotations=mutating("Set Non-Verbal Feedback"),
    )
    async def set_nonverbal_feedback(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        status: Annotated[NvfStatus, Field(description="Feedback to show, or 'none' to clear.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            kind = None if status == "none" else _NVF_ALIASES.get(status, status)
            if kind is not None and kind not in {n["value"] for n in NONVERBAL_FEEDBACK}:
                raise fail(f"status {status!r} is not a non-verbal feedback value.")
            return in_room(number, lambda: client.patch(f"/api/v1/meetings/{number}/participant/nvf", {"kind": kind}))

        return await run(_run)

    @mcp.tool(
        name="send_reaction",
        description=(
            "Send an emoji reaction that floats on screen for everyone in a meeting you have "
            "joined. emoji must be one of the six reaction buttons: \U0001F44F (clap), "
            "\U0001F44D (thumbs up), \U0001F602 (joy), \U0001F62E (open mouth / surprised), "
            "❤️ (heart), \U0001F389 (tada / celebrate). You may pass the emoji itself or "
            "its name."
        ),
        structured_output=True,
        annotations=additive("Send Emoji Reaction"),
    )
    async def send_reaction(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        emoji: Annotated[str, Field(description="Reaction emoji or its name (clap, thumbs up, joy, surprised, heart, tada).")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            text = emoji.strip()
            value = _EMOJI_BY_LABEL.get(text.lower()) or _EMOJI_ALIASES.get(text, text)
            if value not in _ALLOWED_EMOJIS:
                allowed = " ".join(e["emoji"] for e in REACTION_EMOJIS)
                raise fail(f"emoji {emoji!r} is not one of the meeting reactions: {allowed}")
            return in_room(number, lambda: client.post(f"/api/v1/meetings/{number}/reactions", {"emoji": value}))

        return await run(_run)
