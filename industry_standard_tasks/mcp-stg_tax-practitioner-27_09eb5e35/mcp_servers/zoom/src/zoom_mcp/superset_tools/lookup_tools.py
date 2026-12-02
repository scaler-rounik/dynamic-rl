"""Discovery tools: find meetings, templates, directory users and the UI's option lists.

Read-only, over the routes the Meetings pages call (``GET /api/v1/meetings``,
``/api/v1/meetings/{id}``, ``/api/v1/meetings/trashcan/list``). They return the 11-digit
``meeting_id`` every other tool takes.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from zoom_mcp import client
from zoom_mcp.superset_tools import _evidence as evidence
from zoom_mcp.superset_tools import _meeting_form as form_rules
from zoom_mcp.superset_tools._common import (
    backend_now,
    current_profile,
    fail,
    form_start,
    invite_link,
    list_participants,
    meeting_identity,
    public_meeting,
    resolve_meeting,
    ro,
    run,
    trashed_meetings,
    ui_constants,
)

FieldOptions = Literal[
    "meeting_time_zones",
    "profile_time_zones",
    "date_formats",
    "phone_country_codes",
    "region_countries",
    "interpretation_languages",
    "sign_languages",
    "reaction_emojis",
    "nonverbal_feedback",
]

REACTION_EMOJIS = [
    {"emoji": "\U0001F44F", "label": "Clap"},
    {"emoji": "\U0001F44D", "label": "Thumbs up"},
    {"emoji": "\U0001F602", "label": "Joy"},
    {"emoji": "\U0001F62E", "label": "Open mouth"},
    {"emoji": "❤️", "label": "Heart"},
    {"emoji": "\U0001F389", "label": "Tada"},
]

NONVERBAL_FEEDBACK = [
    {"value": "hand", "label": "Raise Hand"},
    {"value": "yes", "label": "Yes"},
    {"value": "no", "label": "No"},
    {"value": "slower", "label": "Slow down"},
    {"value": "faster", "label": "Speed up"},
    {"value": "coffee", "label": "I'm away"},
    {"value": "brb", "label": "Be right back"},
]


_GMT_RE = re.compile(r"GMT([+-])(\d{1,2}):(\d{2})")


def _end_instant(read: dict[str, Any]) -> datetime | None:
    """When a meeting finishes, as a UTC instant — MeetingsContent/helpers.ts parseDateTime().

    The form's date/time is wall-clock time in the meeting's own time zone; the web UI subtracts
    the ``(GMT±hh:mm)`` offset of the time-zone label and adds the duration.
    """
    start = form_start(read)
    if start is None:
        return None
    match = _GMT_RE.search(read.get("timeZone") or "")
    offset = timedelta()
    if match:
        minutes = int(match.group(2)) * 60 + int(match.group(3))
        offset = timedelta(minutes=minutes if match.group(1) == "+" else -minutes)
    return start - offset + timedelta(minutes=int(read.get("durationMinutes") or 0))


def _invitees(read: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"name": i.get("name"), "email": i.get("email")} for i in read.get("invitees") or []]


def _list_row(read: dict[str, Any]) -> dict[str, Any]:
    row = meeting_identity(read)
    # The list routes do not carry the row id (get_meeting reports it when known), and every
    # row of a list is the user's own meeting in the same trash state.
    for key in ("row_id", "hosted_by_me", "in_trash"):
        del row[key]
    if row["deleted_at"] is None:
        del row["deleted_at"]
    row["description"] = read.get("description") or None
    row["invitees"] = _invitees(read)
    row["recurring"] = bool(read.get("recurring"))
    return row


def register_lookup_tools(mcp: FastMCP) -> None:
    """Register the read-only discovery tools."""

    @mcp.tool(
        name="check_backend_status",
        description=(
            "Check that this MCP server can reach the Zoom backend, and read the workspace's "
            "current date. Returns the backend health, 'backend_time' — the app's current date "
            "and time in UTC, which is the workspace's own clock (it may stand still) and not "
            "the terminal's — and the signed-in user every tool acts as. Use it first when other "
            "tools report connection errors. The server holds no credential: it only uses the "
            "app's own feature routes."
        ),
        structured_output=True,
        annotations=ro("Check Backend Status"),
    )
    async def check_backend_status() -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            health = client.get("/api/health") or {}
            me = current_profile()
            return {
                "backend_reachable": True,
                "backend_status": health.get("status"),
                "database": health.get("database"),
                "backend_time": health.get("timestamp"),
                "signed_in_user": {"id": me.get("id"), "display_name": me.get("display_name"), "email": me.get("email")},
            }

        return await run(_run)

    @mcp.tool(
        name="list_meetings",
        description=(
            "List the meetings you host (not the ones in the trash), oldest first. Use it to find "
            "a meeting before reading, editing, deleting, starting or joining it. Each row has "
            "the 11-digit 'meeting_id' (accepted by every other tool), topic, the full "
            "description, the invitees (name and email), start_time, duration_minutes, time_zone "
            "and whether it recurs. start_time is the date and time shown on the meeting form: "
            "wall-clock time in the meeting's own time_zone, NOT converted to UTC — pass that "
            "same local date / time to update_meeting. Filters: query (case-insensitive "
            "substring of the topic, the description, or an invitee's name or email); when = "
            "'upcoming' (not finished yet at the app's current time — the Upcoming tab), "
            "'previous' (already finished — the Previous tab) or 'all' (a recurring meeting is "
            "judged by its first occurrence); from_date / to_date (YYYY-MM-DD, inclusive, on the "
            "start date). 'current_time' in the result is the app's current time in UTC — the "
            "workspace's own clock, not the terminal's. Many meetings share a topic, so narrow "
            "by date; get_meeting then gives one meeting's settings and the summaries, "
            "recordings and transcripts captured from it. At most 'limit' rows come back, "
            "starting at 'offset'; 'total' counts every match and 'next_offset' is the offset of "
            "the next part (null when this was the last). When the filters match nothing, "
            "'note' says what was searched."
        ),
        structured_output=True,
        annotations=ro("List Meetings"),
    )
    async def list_meetings(
        query: Annotated[str, Field(description="Substring of the topic, description or an invitee's name / email.")] = "",
        when: Annotated[Literal["all", "upcoming", "previous"], Field(description="Relative to the app's current time.")] = "all",
        from_date: Annotated[str | None, Field(description="Earliest start date, YYYY-MM-DD.")] = None,
        to_date: Annotated[str | None, Field(description="Latest start date, YYYY-MM-DD.")] = None,
        limit: Annotated[int, Field(description="Maximum rows to return (1-500).", ge=1, le=500)] = 200,
        offset: Annotated[int, Field(description="Rows to skip: 0, or the 'next_offset' of the previous part.", ge=0)] = 0,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            now = backend_now()
            lo = hi = None
            if from_date:
                mm, dd, yyyy = form_rules.parse_date(from_date, "from_date").split("/")
                lo = datetime(int(yyyy), int(mm), int(dd))
            if to_date:
                mm, dd, yyyy = form_rules.parse_date(to_date, "to_date").split("/")
                hi = datetime(int(yyyy), int(mm), int(dd), 23, 59, 59)
            needle = query.strip().lower()
            meetings = []
            for read in evidence.my_meetings():
                start = form_start(read)
                if lo is not None and (start is None or start < lo):
                    continue
                if hi is not None and (start is None or start > hi):
                    continue
                row = _list_row(read)
                if needle:
                    haystack = [row["topic"] or "", row["description"] or ""]
                    haystack += [f"{p['name'] or ''} {p['email'] or ''}" for p in row["invitees"]]
                    if not any(needle in text.lower() for text in haystack):
                        continue
                if when != "all":
                    end = _end_instant(read)
                    finished = end is not None and end < now
                    if finished != (when == "previous"):
                        continue
                meetings.append(row)
            meetings.sort(key=lambda m: (m["start_time"] or "", m["meeting_id"]))
            total = len(meetings)
            meetings = meetings[offset:offset + limit]
            end = offset + len(meetings)
            out: dict[str, Any] = {
                "total": total,
                "returned": len(meetings),
                "offset": offset,
                "next_offset": end if end < total else None,
                "current_time": now.isoformat(),
                "meetings": meetings,
            }
            if total == 0 and (needle or when != "all" or from_date or to_date):
                asked = [f"query {query.strip()!r}"] if needle else []
                asked += [f"when='{when}'"] if when != "all" else []
                asked += ["the date range"] if from_date or to_date else []
                out["note"] = (
                    f"No meeting you host matches {' and '.join(asked)}. query is looked for in the "
                    "topic, the description and the invitees' names and emails — not in summaries, "
                    "transcripts or chat, and not in the trash (list_trashed_meetings)."
                )
            elif offset >= total > 0:
                out["note"] = f"offset {offset} is past the last of the {total} matching meetings."
            return out

        return await run(_run)

    @mcp.tool(
        name="get_meeting",
        description=(
            "Get one meeting's details: topic, full description, date/time (start_time is the "
            "form's local wall-clock time in time_zone), duration, passcode and invite link, "
            "host, and under 'settings' everything the meeting form holds — invitees, waiting "
            "room, encryption, host/participant video, audio option, join before host, mute upon "
            "entry, automatic recording, alternative hosts, region block, interpretation and "
            "recurrence. 'related' lists what was captured from the meeting — its summaries "
            "(read one with get_summary), recordings (get_recording, get_recording_transcript) "
            "and transcripts (get_transcript); 'linked_by' says whether the app itself links the "
            "item to the meeting ('recording.meeting_id') or it was matched here by topic and "
            "time ('topic+time', the only thing the app shows for summaries and standalone "
            "transcripts). meeting_id is the 11-digit meeting number, or the numeric row id of "
            "one of your active meetings; a meeting in the trash is addressed by its meeting "
            "number. 'row_id' is the numeric row id when the backend reveals it (you passed it, "
            "or the meeting has participants), else null. For a meeting you do not host only the "
            "number and host ids are available ('settings' is null)."
        ),
        structured_output=True,
        annotations=ro("Get Meeting"),
    )
    async def get_meeting(
        meeting_id: Annotated[str, Field(description="11-digit meeting number or meeting row id.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            info = resolve_meeting(meeting_id, allow_trashed=True)
            read = info.get("read")
            number = str(info["meeting_id"])
            participants: list[dict[str, Any]] = []
            if not info["in_trash"]:
                participants = list_participants(number)
                if "host_id" not in info:
                    host_state = client.get(f"/api/v1/meetings/{number}/host-state")
                    info["host_id"] = host_state.get("host_id")
                    info["original_host_id"] = host_state.get("original_host_id")
            out = public_meeting(info, participants)
            if read is None:
                return {**out, "settings": None, "related": None}
            out["description"] = read.get("description") or None
            out["passcode"] = read.get("passcode") or None
            out["invite_link"] = invite_link(number, read.get("passcode"))
            out["invitees"] = _invitees(read)
            out["participant_count"] = len(participants)
            return {**out, "settings": read, "related": evidence.evidence_for_meeting(read)}

        return await run(_run)

    @mcp.tool(
        name="list_trashed_meetings",
        description=(
            "List the meetings in your trash (Recently Deleted), most recently deleted first, "
            "with the 11-digit meeting_id, topic, start_time and deleted_at. Use it before "
            "recover_meeting, permanently_delete_meeting or empty_meeting_trash, which take that "
            "meeting_id."
        ),
        structured_output=True,
        annotations=ro("List Trashed Meetings"),
    )
    async def list_trashed_meetings() -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            meetings = [_list_row(read) for read in trashed_meetings()]
            return {"total": len(meetings), "meetings": meetings}

        return await run(_run)

    @mcp.tool(
        name="list_meeting_templates",
        description=(
            "List the meeting templates available to you (your own plus the built-in system "
            "templates) with id, name, is_system and saved settings. Pass a template id to "
            "schedule_meeting(template_id=…)."
        ),
        structured_output=True,
        annotations=ro("List Meeting Templates"),
    )
    async def list_meeting_templates() -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            templates = client.get("/api/v1/meeting-templates") or []
            return {"total": len(templates), "templates": templates}

        return await run(_run)

    @mcp.tool(
        name="search_users",
        description=(
            "Search the company directory (everyone except you) by name or email substring. Use "
            "it to find people to invite to a meeting or to name as alternative hosts. An empty "
            "query lists the directory alphabetically. Returns id, name and email, at most "
            "'limit' people; 'has_more' is true when the directory holds further matches (raise "
            "limit, or narrow the query; at the cap of 100 a full list counts as cut)."
        ),
        structured_output=True,
        annotations=ro("Search Directory Users"),
    )
    async def search_users(
        query: Annotated[str, Field(description="Name or email substring; '' lists everyone.")] = "",
        limit: Annotated[int, Field(description="Maximum users to return (1-100).", ge=1, le=100)] = 20,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            # One more than asked for (the route allows 100), to know whether the list was cut.
            users = client.get("/api/v1/employees", params={"q": query.strip(), "limit": min(limit + 1, 100)}) or []
            rows = [{"id": u["id"], "name": u["name"], "email": u["email"]} for u in users[:limit]]
            # At the route's own cap of 100 a full page cannot be told from a cut one.
            return {"total": len(rows), "has_more": len(users) > limit or len(users) == limit == 100, "users": rows}

        return await run(_run)

    @mcp.tool(
        name="list_field_options",
        description=(
            "List the allowed values of a dropdown / picker in the app, so another tool's "
            "argument can be chosen exactly. field is one of: 'meeting_time_zones' (Schedule "
            "Meeting time zone labels), 'profile_time_zones' (profile time zone ids), "
            "'date_formats', 'phone_country_codes' (dial codes), 'region_countries' (region "
            "approve/block), 'interpretation_languages', 'sign_languages', 'reaction_emojis', "
            "'nonverbal_feedback'. query filters by substring."
        ),
        structured_output=True,
        annotations=ro("List Field Options"),
    )
    async def list_field_options(
        field: Annotated[FieldOptions, Field(description="Which option list to return.")],
        query: Annotated[str, Field(description="Case-insensitive substring filter.")] = "",
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            if field == "reaction_emojis":
                options: list[Any] = list(REACTION_EMOJIS)
            elif field == "nonverbal_feedback":
                options = list(NONVERBAL_FEEDBACK)
            else:
                options = list(ui_constants().get(field) or [])
                if not options:
                    raise fail(f"field {field!r} has no option list.")
            needle = query.strip().lower()
            if needle:
                options = [
                    o for o in options
                    if needle in (o if isinstance(o, str) else " ".join(str(v) for v in o.values())).lower()
                ]
            return {"field": field, "total": len(options), "options": options}

        return await run(_run)
