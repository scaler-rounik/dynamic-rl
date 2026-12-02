"""Shared plumbing for the superset tools: annotations, reference resolution, formatting.

Everything here talks to the backend's HTTP feature routes (``client.py``). There is no
database access and no credential: an id an agent passes is resolved by asking the route the
web UI itself uses, and the signed-in user is whoever ``GET /api/v1/users/me`` says it is.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, TypeVar

from mcp.server.fastmcp.exceptions import ToolError

from zoom_mcp import client

T = TypeVar("T")

_CONSTANTS_PATH = Path(__file__).parent / "_ui_constants.json"
_SLUG_RE = re.compile(r"[A-Za-z0-9_\-]+")


# ── annotations ──────────────────────────────────────────────────────────────
def ro(title: str) -> dict[str, Any]:
    """Read-only tool: title + readOnlyHint only (repo annotation policy)."""
    return {"title": title, "readOnlyHint": True}


def additive(title: str) -> dict[str, Any]:
    """Write tool that only INSERTs — never mutates or deletes a pre-existing row."""
    return {"title": title, "readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}


def mutating(title: str) -> dict[str, Any]:
    """Write tool that may overwrite, delete or irreversibly transition existing data."""
    return {"title": title, "readOnlyHint": False, "destructiveHint": True, "openWorldHint": False}


# ── execution ────────────────────────────────────────────────────────────────
async def run(fn: Callable[[], T]) -> T:
    """Run blocking backend calls off the event loop."""
    return await asyncio.to_thread(fn)


def fail(message: str) -> ToolError:
    """Build the error a tool raises for a rejected argument."""
    return ToolError(message)


# ── UI option lists ──────────────────────────────────────────────────────────
@lru_cache(maxsize=1)
def ui_constants() -> dict[str, Any]:
    """Option lists the web UI hard-codes (time zones, countries, date formats, …)."""
    with open(_CONSTANTS_PATH, encoding="utf-8") as f:
        return json.load(f)


# ── time ─────────────────────────────────────────────────────────────────────
def backend_now() -> datetime:
    """The app's current time (UTC, possibly frozen), from ``GET /api/health``."""
    stamp = str((client.get("/api/health") or {}).get("timestamp") or "")
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return datetime.utcnow()


def parse_stamp(value: Any) -> datetime | None:
    """A backend timestamp (ISO, with or without ``Z``) as a naive datetime."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def form_start(read: dict[str, Any]) -> datetime | None:
    """A meeting's start as the form shows it: ``date`` MM/DD/YYYY + ``time`` h:mm + AM/PM.

    This is wall-clock time in the meeting's own time zone, never converted to UTC.
    """
    try:
        mm, dd, yyyy = (int(p) for p in str(read.get("date") or "").split("/"))
        hour_text, minute_text = str(read.get("time") or "").split(":")
        hour, minute = int(hour_text), int(minute_text)
    except ValueError:
        return None
    ampm = read.get("ampm")
    if ampm == "PM" and hour < 12:
        hour += 12
    if ampm == "AM" and hour == 12:
        hour = 0
    try:
        return datetime(yyyy, mm, dd, hour, minute)
    except ValueError:
        return None


# ── meeting resolution ───────────────────────────────────────────────────────
# ASCII digits only: what comes out goes into request paths (``/api/v1/meetings/{key}``).
_JOIN_URL_RE = re.compile(r"/(?:j|wc|meeting)/(\d{1,12})", re.ASCII)


def _normalize_meeting_ref(ref: str | int) -> str:
    text = str(ref).strip()
    match = _JOIN_URL_RE.search(text)
    if match:
        return match.group(1)
    compact = re.sub(r"[\s\-]", "", text)
    if not (compact.isascii() and compact.isdigit()) or len(compact) > 12:
        raise fail(
            f"meeting_id {ref!r} is not valid: pass the 11-digit meeting number "
            "(e.g. '85690725967') or the numeric meeting row id."
        )
    return compact


def meeting_identity(read: dict[str, Any], row_id: int | None = None) -> dict[str, Any]:
    """Identity + scheduling facts of a meeting, from the backend's meeting payload.

    ``meeting_id`` is the 11-digit meeting number every tool accepts. ``row_id`` is the numeric
    row id when the backend reveals it (the reference was a row id, or the meeting has
    participant rows); it is ``None`` otherwise — no route returns it for a meeting nobody
    has joined.
    """
    start = form_start(read)
    return {
        "meeting_id": str(read["id"]),
        "row_id": row_id,
        "topic": read.get("topic"),
        "start_time": start.isoformat() if start else None,
        "duration_minutes": read.get("durationMinutes"),
        "time_zone": read.get("timeZone") or None,
        "hosted_by_me": True,
        "in_trash": read.get("deletedAt") is not None,
        "deleted_at": read.get("deletedAt"),
    }


def invite_link(number: str, passcode: str | None) -> str:
    """The invite link the meeting page shows (``lib/invitation.ts`` buildInviteLink)."""
    from urllib.parse import quote

    return f"/j/{number}?pwd={quote(passcode or '', safe='')}"


def trashed_meetings() -> list[dict[str, Any]]:
    return client.get("/api/v1/meetings/trashcan/list") or []


def resolve_meeting(ref: str | int, *, allow_trashed: bool = False) -> dict[str, Any]:
    """Find a meeting by its 11-digit meeting number or, for one of your active meetings, by
    its numeric row id (``GET /api/v1/meetings/{ref}`` accepts both).

    Returns ``meeting_identity`` plus ``read`` (the backend's full meeting payload) for one of
    your own meetings. A meeting you do not host is known only by its number: the result then
    carries ``hosted_by_me: False`` and the host ids, nothing else. A meeting in the trash is
    addressed by its meeting number (the trash routes take nothing else).
    """
    key = _normalize_meeting_ref(ref)
    try:
        read = client.get(f"/api/v1/meetings/{key}")
    except client.BackendError as exc:
        if exc.status != 404:
            raise
        read = None
    if read is not None:
        number = str(read["id"])
        info = meeting_identity(read, row_id=int(key) if key != number else None)
        info["read"] = read
        return info

    for trashed in trashed_meetings():
        if str(trashed["id"]) == key:
            if not allow_trashed:
                raise fail(
                    f"Meeting {key} ('{trashed.get('topic')}') is in the trash. "
                    "Recover it with recover_meeting before using it."
                )
            info = meeting_identity(trashed)
            info["read"] = trashed
            return info

    try:
        host_state = client.get(f"/api/v1/meetings/{key}/host-state")
    except client.BackendError as exc:
        if exc.status != 404:
            raise
        host_state = None
    if host_state is not None:
        # The meeting exists but its settings are only readable by its host.
        return {
            "meeting_id": key,
            "row_id": None,
            "topic": None,
            "start_time": None,
            "duration_minutes": None,
            "time_zone": None,
            "hosted_by_me": False,
            "in_trash": False,
            "deleted_at": None,
            "host_id": host_state.get("host_id"),
            "original_host_id": host_state.get("original_host_id"),
            "read": None,
        }
    summary = summary_shown_as(key)
    if summary is not None:
        raise fail(
            f"{key} is not a meeting number: it is the ID the Summaries page prints for summary "
            f"{summary['id']} ('{summary.get('topic')}'), which is taken from the summary's "
            "meeting_uuid. The meeting that summary belongs to is given as 'meeting' by "
            "get_summary and list_summaries."
        )
    raise fail(
        f"No meeting matches meeting_id {ref!r}. Use list_meetings to find the 11-digit "
        "meeting number; a meeting in the trash (list_trashed_meetings) is addressed by its "
        "meeting number, not by a row id."
    )


def public_meeting(info: dict[str, Any], participants: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """The identity a tool returns: without the raw payload, with the row id filled in from the
    meeting's participant rows when they are at hand."""
    out = {k: v for k, v in info.items() if k != "read"}
    if out.get("row_id") is None and participants:
        out["row_id"] = participants[0].get("meeting_id")
    return out


def meeting_number(ref: str | int, *, allow_trashed: bool = False) -> str:
    """Shorthand: the 11-digit meeting number for a meeting reference."""
    return str(resolve_meeting(ref, allow_trashed=allow_trashed)["meeting_id"])


# ── acting user / participants ───────────────────────────────────────────────
def current_profile() -> dict[str, Any]:
    """The backend's own notion of the signed-in user (GET /api/v1/users/me)."""
    return client.get("/api/v1/users/me")


def list_participants(number: str) -> list[dict[str, Any]]:
    return client.get(
        f"/api/v1/meetings/{number}/participants",
        not_found=f"Meeting {number} was not found.",
    )


def self_participant(number: str, *, active_only: bool = True) -> dict[str, Any]:
    """The signed-in user's participant row in a meeting (must have joined)."""
    me = current_profile()
    for p in list_participants(number):
        if p.get("user_id") == me["id"]:
            if active_only and p.get("status") != "in_meeting":
                raise fail(
                    f"You are not currently in meeting {number} (your participant status is "
                    f"'{p.get('status')}'). Call join_meeting first."
                )
            return p
    raise fail(f"You have not joined meeting {number}. Call join_meeting first.")


def in_room(number: str, call: Callable[[], T]) -> T:
    """Run a call that needs the signed-in user INSIDE the meeting room.

    The backend answers such calls with a bare "not an active participant"; say what to do.
    """
    try:
        return call()
    except client.BackendError as exc:
        text = str(exc)
        if "active participant" in text.lower() or "not active in this meeting" in text.lower():
            raise fail(
                f"{text}: you are not currently in meeting {number}. Call join_meeting first."
            ) from exc
        raise


def require_participant(number: str, participant_id: int) -> dict[str, Any]:
    """A participant row of the meeting, by participant id."""
    for p in list_participants(number):
        if p.get("id") == participant_id:
            return p
    raise fail(
        f"participant_id {participant_id} is not a participant of meeting {number}. "
        "Use list_meeting_participants to get valid participant ids."
    )


# ── recordings ───────────────────────────────────────────────────────────────
RECORDING_LISTS = {
    "cloud": "/api/v1/recordings/cloud",
    "local": "/api/v1/recordings/local",
    "shared": "/api/v1/recordings/shared",
    "trash": "/api/v1/recordings/trash",
}


def recording_rows(view: str) -> list[dict[str, Any]]:
    return (client.get(RECORDING_LISTS[view]) or {}).get("recordings", [])


def meeting_number_of_recording(rec: dict[str, Any]) -> str | None:
    """The 11-digit number of the meeting a recording belongs to.

    The recording detail route carries it as ``meeting_id_display`` ('NNN NNNN NNNN'); the list
    routes leave that field empty.
    """
    digits = re.sub(r"\D", "", str(rec.get("meeting_id_display") or ""))
    return digits or None


def resolve_recording(ref: str | int) -> dict[str, Any]:
    """Find a recording you own or that is shared with you, by uuid (e.g. 'rec-pit-001') or
    numeric id. Returns the backend's recording detail (id, uuid, topic, name, files, …)."""
    text = str(ref).strip()
    detail: dict[str, Any] | None = None
    if _SLUG_RE.fullmatch(text):
        try:
            detail = client.get(f"/api/v1/recordings/{text}")
        except client.BackendError as exc:
            if exc.status != 404:
                raise
    if detail is None and text.isdigit():
        wanted = int(text)
        for view in RECORDING_LISTS:
            match = next((r for r in recording_rows(view) if r.get("id") == wanted), None)
            if match is not None:
                detail = client.get(
                    f"/api/v1/recordings/{match['uuid']}",
                    not_found=f"Recording {match['uuid']} is not available to you.",
                )
                break
    if detail is None:
        raise fail(
            f"No recording matches {ref!r}. Use list_recordings to find the recording uuid "
            "or numeric id (permanently deleted recordings cannot be found)."
        )
    return detail


# ── transcripts ──────────────────────────────────────────────────────────────
def transcript_rows(trash: bool = False) -> list[dict[str, Any]]:
    path = "/api/v1/recordings/transcripts/trash" if trash else "/api/v1/recordings/transcripts"
    return (client.get(path) or {}).get("transcripts", [])


def transcript_ids(refs: list[str]) -> list[str]:
    """Normalise transcript references to the app's source-prefixed ids.

    ``t:<uuid>`` is a standalone transcript, ``r:<uuid>`` the transcript attached to a
    recording. A bare uuid is looked up in the Transcripts tab and its trash (standalone
    first). Numeric transcript row ids are not accepted: no route exposes them.
    """
    known: list[dict[str, Any]] | None = None
    out: list[str] = []
    for raw in refs:
        text = str(raw).strip()
        if text.startswith(("t:", "r:")) and len(text) > 2:
            out.append(text)
            continue
        if known is None:
            known = transcript_rows(False) + transcript_rows(True)
        match = next((t for t in known if t.get("uuid") == text and t.get("source") == "transcript"), None)
        if match is None:
            match = next((t for t in known if t.get("uuid") == text), None)
        if match is None:
            raise fail(
                f"transcript id {raw!r} is not known. Use the 'id' values from list_transcripts "
                "(e.g. 't:rec-pit-001' or 'r:rec-pit-001'), or a transcript uuid."
            )
        out.append(str(match["id"]))
    return out


# ── summaries ────────────────────────────────────────────────────────────────
def summary_rows(trash: bool = False, **params: Any) -> list[dict[str, Any]]:
    query = {"trash": "true" if trash else "false", **params}
    return (client.get("/api/v1/summaries", params=query) or {}).get("summaries", [])


def shown_meeting_id(meeting_uuid: Any) -> str | None:
    """The 'ID' the Summaries list and a summary's page print for a summary — formatMeetingId()
    in SummariesContent.tsx / SummaryDetail.tsx: the first 11 digits found in ``meeting_uuid``,
    grouped 3-4-4, or the uuid itself when it holds fewer. It is what the page's search box
    matches as "Meeting ID"; it is not the meeting number the Meetings pages show."""
    if not meeting_uuid:
        return None
    digits = re.sub(r"\D", "", str(meeting_uuid))
    if len(digits) >= 11:
        return f"{digits[:3]} {digits[3:7]} {digits[7:11]}"
    return str(meeting_uuid)


def summary_shown_as(digits: str) -> dict[str, Any] | None:
    """The summary whose page prints these 11 digits as its ID, if there is one. Used to tell a
    caller who passes that ID as a meeting number what the number really is."""
    if len(digits) != 11 or not digits.isdigit():
        return None
    for row in summary_rows(False) + summary_rows(True):
        if (shown_meeting_id(row.get("meeting_uuid")) or "").replace(" ", "") == digits:
            return row
    return None


# ── text ─────────────────────────────────────────────────────────────────────
# A real tag starts with a letter: "revenue < $100k and > $50k" is text, not markup.
_TAG_RE = re.compile(r"</?[A-Za-z][^<>]*>")
_BLOCK_END_RE = re.compile(r"</(p|div|li|h[1-6])>|<br\s*/?>", re.IGNORECASE)


def plain_text(value: str | None) -> str:
    """Rich-text HTML (as the summary editor stores it) -> the text a reader sees.

    Text without a tag passes through unchanged; block ends become line breaks.
    """
    import html as html_lib

    if not value:
        return ""
    if not _TAG_RE.search(value):
        return value
    text = _BLOCK_END_RE.sub("\n", value)
    text = html_lib.unescape(_TAG_RE.sub("", text))
    return "\n".join(line.rstrip() for line in text.split("\n")).strip()
