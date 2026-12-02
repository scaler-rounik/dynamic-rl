"""Breakout rooms: create a session, manage its rooms, assign participants, open / close.

Backed by ``/api/rest/meeting/{meeting_id}/breakouts…`` (the Breakout Rooms dialog of the
meeting room). A meeting has at most one active (not closed) session; the tools default to it.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from zoom_mcp import client
from zoom_mcp.superset_tools._common import (
    additive,
    fail,
    meeting_number,
    mutating,
    require_participant,
    ro,
    run,
)

AssignMode = Literal["automatic", "manual", "self_select"]
_MODE_INT = {"automatic": 0, "manual": 1, "self_select": 2}
_MODE_NAME = {v: k for k, v in _MODE_INT.items()}


def _base(number: str) -> str:
    return f"/api/rest/meeting/{number}/breakouts"


def _session_view(number: str, payload: dict[str, Any] | None) -> dict[str, Any]:
    result = (payload or {}).get("result")
    if result is None:
        return {"meeting_id": number, "session": None}
    session = {
        "session_id": result["id"],
        "status": result["status"],
        "mode": _MODE_NAME.get(result.get("mode"), result.get("mode")),
        "rooms": [
            {
                "room_id": room["id"],
                "name": room["name"],
                "display_order": room["displayOrder"],
                "members": [
                    {"participant_id": m["participantId"], "display_name": m["displayName"], "role": m["role"]}
                    for m in room.get("members", [])
                ],
            }
            for room in result.get("rooms", [])
        ],
        "assignable_participants": [
            {
                "participant_id": p["participantId"],
                "display_name": p["displayName"],
                "role": p["role"],
                "assigned_room_id": p.get("assignedRoomId"),
            }
            for p in result.get("availableParticipants", [])
        ],
    }
    return {"meeting_id": number, "session": session}


def _active_session(number: str, session_id: int | None) -> int:
    if session_id is not None:
        return session_id
    current = (client.get(f"{_base(number)}/current") or {}).get("result")
    if current is None:
        raise fail(
            f"Meeting {number} has no active breakout session. Call create_breakout_session first."
        )
    return int(current["id"])


def _require_room(number: str, session: int, room_id: int) -> dict[str, Any]:
    current = (client.get(f"{_base(number)}/current") or {}).get("result")
    rooms = current.get("rooms", []) if current and current.get("id") == session else []
    for room in rooms:
        if room["id"] == room_id:
            return room
    valid = ", ".join(f"{r['id']} ({r['name']})" for r in rooms) or "none"
    raise fail(
        f"room_id {room_id} is not a room of breakout session {session} of meeting {number}. "
        f"Rooms: {valid}. Use get_breakout_session."
    )


def register_breakout_tools(mcp: FastMCP) -> None:
    """Register breakout-room tools."""

    @mcp.tool(
        name="get_breakout_session",
        description=(
            "Get a meeting's active breakout session: session_id, status ('not_started' | "
            "'open'), mode, its rooms (room_id, name, members) and the participants that can be "
            "assigned with the room each is in. 'session' is null when none exists."
        ),
        structured_output=True,
        annotations=ro("Get Breakout Session"),
    )
    async def get_breakout_session(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            return _session_view(number, client.get(f"{_base(number)}/current"))

        return await run(_run)

    @mcp.tool(
        name="create_breakout_session",
        description=(
            "Create breakout rooms for a meeting ('Breakout Rooms' → Create). rooms is how many "
            "rooms to create, 1-50; they are named 'Room 1', 'Room 2', …. mode 'automatic' "
            "(default — the only option the dialog enables) spreads the non-host participants "
            "currently in the meeting across the rooms round-robin; 'manual' and 'self_select' "
            "create empty rooms. Any earlier session of the meeting is closed and replaced. The "
            "new session starts 'not_started' — call open_breakout_rooms to open it."
        ),
        structured_output=True,
        annotations=mutating("Create Breakout Session"),
    )
    async def create_breakout_session(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        rooms: Annotated[int, Field(description="Number of rooms to create (1-50).", ge=1, le=50)] = 1,
        mode: Annotated[AssignMode, Field(description="'automatic', 'manual' or 'self_select'.")] = "automatic",
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            created = client.post(_base(number), {"rooms": rooms, "mode": _MODE_INT[mode]})
            return _session_view(number, created)

        return await run(_run)

    @mcp.tool(
        name="add_breakout_room",
        description=(
            "Add one more room to a meeting's breakout session ('+ Add Room'). Without a name the "
            "room gets the next ordinal name ('Room N' — numbers of deleted rooms are not "
            "reused). session_id defaults to the meeting's active session."
        ),
        structured_output=True,
        annotations=additive("Add Breakout Room"),
    )
    async def add_breakout_room(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        name: Annotated[str | None, Field(description="Room name; omit for the default 'Room N'.")] = None,
        session_id: Annotated[int | None, Field(description="Breakout session id; defaults to the active one.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            session = _active_session(number, session_id)
            trimmed = name.strip() if name else ""
            if len(trimmed) > 255:
                raise fail("name is too long: a room name may be at most 255 characters.")
            body = {"name": trimmed} if trimmed else {}
            return _session_view(number, client.post(f"{_base(number)}/{session}/rooms", body))

        return await run(_run)

    @mcp.tool(
        name="rename_breakout_room",
        description=(
            "Rename a breakout room. name is trimmed, must not be empty and may be at most 255 "
            "characters. room_id comes from get_breakout_session; session_id defaults to the "
            "meeting's active session."
        ),
        structured_output=True,
        annotations=mutating("Rename Breakout Room"),
    )
    async def rename_breakout_room(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        room_id: Annotated[int, Field(description="Room id from get_breakout_session.")],
        name: Annotated[str, Field(description="New room name (1-255 characters).")],
        session_id: Annotated[int | None, Field(description="Breakout session id; defaults to the active one.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            trimmed = name.strip()
            if not trimmed:
                raise fail("name cannot be empty.")
            if len(trimmed) > 255:
                raise fail("name is too long: a room name may be at most 255 characters.")
            session = _active_session(number, session_id)
            return _session_view(
                number,
                client.patch(f"{_base(number)}/{session}/rooms/{room_id}", {"name": trimmed}),
            )

        return await run(_run)

    @mcp.tool(
        name="delete_breakout_room",
        description=(
            "Delete a breakout room; the participants assigned to it become unassigned. The last "
            "remaining room of a session cannot be deleted. room_id comes from "
            "get_breakout_session; session_id defaults to the meeting's active session."
        ),
        structured_output=True,
        annotations=mutating("Delete Breakout Room"),
    )
    async def delete_breakout_room(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        room_id: Annotated[int, Field(description="Room id from get_breakout_session.")],
        session_id: Annotated[int | None, Field(description="Breakout session id; defaults to the active one.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            session = _active_session(number, session_id)
            return _session_view(
                number, client.delete(f"{_base(number)}/{session}/rooms/{room_id}", {})
            )

        return await run(_run)

    @mcp.tool(
        name="open_breakout_rooms",
        description=(
            "Open all breakout rooms of a meeting's session ('Open All Rooms') so participants "
            "can enter their assigned rooms. Sets the session status to 'open'. session_id "
            "defaults to the meeting's active session."
        ),
        structured_output=True,
        annotations=mutating("Open All Breakout Rooms"),
    )
    async def open_breakout_rooms(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        session_id: Annotated[int | None, Field(description="Breakout session id; defaults to the active one.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            session = _active_session(number, session_id)
            return _session_view(number, client.post(f"{_base(number)}/{session}/open"))

        return await run(_run)

    @mcp.tool(
        name="close_breakout_rooms",
        description=(
            "Close all breakout rooms of a meeting's session ('Close All Rooms'), returning "
            "participants to the main meeting. The rooms and assignments are kept and the session "
            "status goes back to 'not_started', so it can be opened again. session_id defaults "
            "to the meeting's active session."
        ),
        structured_output=True,
        annotations=mutating("Close All Breakout Rooms"),
    )
    async def close_breakout_rooms(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        session_id: Annotated[int | None, Field(description="Breakout session id; defaults to the active one.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            session = _active_session(number, session_id)
            return _session_view(number, client.post(f"{_base(number)}/{session}/close"))

        return await run(_run)

    @mcp.tool(
        name="assign_participant_to_breakout_room",
        description=(
            "Assign a participant to a breakout room. If they were in another room of the same "
            "session, that assignment is replaced (this is also how you move someone). "
            "participant_id comes from list_meeting_participants / get_breakout_session and must "
            "belong to this meeting; room_id from get_breakout_session. session_id defaults to "
            "the meeting's active session."
        ),
        structured_output=True,
        annotations=mutating("Assign Participant To Breakout Room"),
    )
    async def assign_participant_to_breakout_room(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        room_id: Annotated[int, Field(description="Target room id.")],
        participant_id: Annotated[int, Field(description="Participant id to assign.")],
        session_id: Annotated[int | None, Field(description="Breakout session id; defaults to the active one.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            session = _active_session(number, session_id)
            require_participant(number, participant_id)
            return _session_view(
                number,
                client.post(
                    f"{_base(number)}/{session}/rooms/{room_id}/assign",
                    {"participantIds": [participant_id]},
                ),
            )

        return await run(_run)

    @mcp.tool(
        name="unassign_participant_from_breakout_room",
        description=(
            "Remove a participant's assignment from a breakout room, leaving them unassigned. "
            "room_id must be the room they are currently in (see get_breakout_session); "
            "session_id defaults to the meeting's active session."
        ),
        structured_output=True,
        annotations=mutating("Unassign Participant From Breakout Room"),
    )
    async def unassign_participant_from_breakout_room(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
        room_id: Annotated[int, Field(description="Room the participant is assigned to.")],
        participant_id: Annotated[int, Field(description="Participant id to unassign.")],
        session_id: Annotated[int | None, Field(description="Breakout session id; defaults to the active one.")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            number = meeting_number(meeting_id)
            session = _active_session(number, session_id)
            room = _require_room(number, session, room_id)
            if not any(m["participantId"] == participant_id for m in room.get("members", [])):
                raise fail(
                    f"participant_id {participant_id} is not assigned to room {room_id} "
                    f"('{room['name']}'). Use get_breakout_session to see who is where."
                )
            return _session_view(
                number,
                client.delete(
                    f"{_base(number)}/{session}/rooms/{room_id}/members/{participant_id}", {}
                ),
            )

        return await run(_run)
