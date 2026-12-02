"""The Zoom-catalog tools, served from the backend's HTTP routes.

``zoom_mcp.server`` (the 1:1 clone endpoint) implements Zoom's seven tools on SQLite. The
superset endpoint runs without a database, so the five that the app's routes can answer are
implemented here again under the same names and with Zoom's input and output schemas:

    get_meeting_assets · get_recording_resource · recordings_list · search_meetings · search_zoom

Not served here, because no HTTP route reads or writes the ``ai_docs`` table:
``create_new_file_with_markdown`` and ``get_file_content``. For the same reason ``search_zoom``
answers ``zoom_doc`` searches with no results; its ``chat`` search covers in-meeting chat.

Differences from the clone that follow from having only the routes:

* ``recordings_list`` has no ``userId`` input: it lists the signed-in user's recordings (the
  backend decides who that is). Its ``id`` is the meeting number, as in Zoom, not a row id.
* A summary or standalone transcript is tied to its meeting by topic and time (see
  ``_evidence.py``); the recording link is the backend's own.
* ``get_meeting_assets`` returns the whole summary: ``summary_plain_text`` and
  ``summary_markdown`` hold every section in page order (Overview, Key Topics, Action Items,
  Q&A, Next Steps), which is what Zoom documents those two fields as. ``summary`` stays the
  Overview. (The clone filled all three with the Overview alone, so what a meeting agreed under
  Action Items could not be read from this tool.)
* Transcripts come back with their timeline filled in (the clone returned it empty), each line
  as the transcript file has it: ``Speaker: words``. A meeting whose only transcript is a
  standalone one (Transcripts tab, no recording transcript) gets that one.
* Whiteboards, Zoom Docs, agenda docs and My Notes have no route and are always empty.
* ``search_meetings`` and ``recordings_list`` page as Zoom documents them: ``next_page_token``
  is set whenever more rows exist than the page holds, and passing it back gives the next
  page. (It used to come back empty always, so rows past ``page_size`` could not be told from
  rows that do not exist.)
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Annotated, Any
from urllib.parse import unquote

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from zoom_mcp import client
from zoom_mcp.superset_tools import _evidence as evidence
from zoom_mcp.superset_tools._common import (
    backend_now,
    current_profile,
    form_start,
    meeting_number_of_recording,
    parse_stamp,
    plain_text,
    recording_rows,
    run,
    summary_rows,
    summary_shown_as,
    transcript_rows,
)

COMPAT_TOOLS = (
    "get_meeting_assets",
    "get_recording_resource",
    "recordings_list",
    "search_meetings",
    "search_zoom",
)
# Zoom-catalog tools the app's routes cannot serve (no route touches ai_docs).
NOT_SERVED = ("create_new_file_with_markdown", "get_file_content")


# ── Zoom-shaped formatting (same rules as zoom_mcp/tools/_helpers.py) ────────
def _zoom_error(message: str, code: str = "bad_request") -> dict[str, Any]:
    return {"error": {"code": code, "message": message}}


def _iso(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ") if value is not None else ""


def _end(start: datetime | None, minutes: Any) -> str:
    return _iso(start + timedelta(minutes=int(minutes or 0))) if start is not None else ""


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _page(value: Any, default: int, hi: int = 300) -> int:
    return max(1, min(hi, _int(value, default)))


_TOKEN_PREFIX = "offset-"


def _page_start(token: str) -> int | None:
    """Where the page a ``next_page_token`` names begins: 0 for no token, None for one this
    server did not issue."""
    text = (token or "").strip()
    if not text:
        return 0
    number = text.removeprefix(_TOKEN_PREFIX)
    if number == text or not number.isdigit():
        return None
    return int(number)


def _next_token(start: int, shown: int, total: int) -> str:
    """The token for the page after this one; empty when this page reached the end."""
    return f"{_TOKEN_PREFIX}{start + shown}" if start + shown < total else ""


def _bad_token(token: str) -> dict[str, Any]:
    return _zoom_error(
        f"next_page_token {token!r} is not a token this tool returned. Leave it out for the first "
        "page, then pass the next_page_token of the previous result exactly as given."
    )


def _bound(value: str, *, end_of_day: bool) -> datetime | None:
    """A ``from`` / ``to`` argument: a date (yyyy-mm-dd) or an ISO datetime."""
    text = (value or "").strip()
    if not text:
        return None
    stamp = parse_stamp(text)
    if stamp is None:
        return None
    if end_of_day and len(text) <= 10:
        stamp = stamp.replace(hour=23, minute=59, second=59)
    return stamp


def _seconds(value: Any) -> str:
    total = float(value or 0)
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{int(hours):02d}:{int(minutes):02d}:{seconds:06.3f}"


def _lines(text: str | None) -> list[str]:
    return [line.strip("-• \t") for line in (text or "").splitlines() if line.strip()]


def _section(detail: dict[str, Any], section_type: str) -> str:
    for sec in detail.get("sections", []):
        if sec.get("section_type") == section_type:
            return sec.get("body") or ""
    return ""


def _overall(detail: dict[str, Any]) -> str:
    """The summary's lead text: its Overview section (first section when it has none)."""
    sections = detail.get("sections", [])
    return _section(detail, "overview") or (sections[0].get("body") or "" if sections else "")


def _whole_summary(detail: dict[str, Any], *, markdown: bool) -> str:
    """The complete summary as its page shows it: every section in order, title then body.

    A section edited in the app is stored as editor HTML; it is given here as the text a
    reader sees. An untouched section is plain text and comes through character for character.
    """
    blocks: list[str] = []
    for sec in detail.get("sections", []):
        title = plain_text(sec.get("title")).strip() or str(sec.get("section_type") or "").strip()
        body = plain_text(sec.get("body"))
        if markdown:
            blocks.append(f"## {title}\n\n{body}".rstrip())
        else:
            blocks.append(f"{title}\n{body}".rstrip())
    return "\n\n".join(blocks)


# ── what belongs to a meeting ────────────────────────────────────────────────
def _not_found(raw: str) -> dict[str, Any]:
    """Zoom's not-found answer; says so when the id is the one a summary's page prints."""
    candidate = unquote(unquote(str(raw or ""))).strip().replace(" ", "")
    summary = summary_shown_as(candidate)
    if summary is not None:
        return _zoom_error(
            f"Meeting '{raw}' not found. {candidate} is not a meeting number: it is the ID the "
            f"Summaries page prints for summary {summary['id']} ('{summary.get('topic')}'), taken "
            "from the summary's meeting_uuid. Pass the meeting number (get_summary gives it as "
            "'meeting'), or that meeting_uuid.",
            "not_found",
        )
    return _zoom_error(f"Meeting '{raw}' not found.", "not_found")


def _find_meeting(raw: str) -> dict[str, Any] | None:
    """Zoom ``meetingId`` (double-encoded) -> one of the user's meetings.

    Accepts the meeting number, the row id, a recording uuid or a summary's meeting uuid.
    """
    candidate = unquote(unquote(str(raw or ""))).strip()
    if not candidate:
        return None
    if candidate.isascii() and candidate.isdigit():  # only such a value goes into the path
        try:
            return client.get(f"/api/v1/meetings/{candidate}")
        except client.BackendError as exc:
            if exc.status != 404:
                raise
            return None
    meetings = evidence.my_meetings()
    for view in ("cloud", "local"):
        for row in recording_rows(view):
            if row.get("uuid") == candidate:
                number = meeting_number_of_recording(client.get(f"/api/v1/recordings/{candidate}"))
                return next((m for m in meetings if str(m["id"]) == number), None)
    for row in summary_rows(False):
        if row.get("meeting_uuid") == candidate:
            detail = client.get(f"/api/v1/summaries/{row['id']}")
            return evidence.meeting_started_at(detail.get("topic"), parse_stamp(detail.get("started_at")), meetings)
    return None


def _assets(read: dict[str, Any]) -> dict[str, Any]:
    """Summary detail, recording detail + playback, and transcript presence of one meeting."""
    related = evidence.evidence_for_meeting(read)
    summary = None
    if related["summaries"]:
        summary = client.get(f"/api/v1/summaries/{related['summaries'][0]['summary_id']}")
    recordings = [client.get(f"/api/v1/recordings/{r['recording']}") for r in related["recordings"] if r["view"] != "shared"]
    return {"summary": summary, "recordings": recordings, "transcripts": related["transcripts"]}


def _cue(seg: dict[str, Any], start_key: str, end_key: str) -> dict[str, str]:
    """One transcript line in Zoom's shape. The text is the transcript file's own cue line,
    'Speaker: words' — without the speaker a reader cannot tell who said it."""
    speaker, text = str(seg.get("speaker") or "").strip(), seg.get("text") or ""
    return {
        "text": f"{speaker}: {text}" if speaker else text,
        start_key: _seconds(seg.get("start_seconds")),
        end_key: _seconds(seg.get("end_seconds")),
    }


def _timeline(uuid: str, start_key: str, end_key: str) -> list[dict[str, str]]:
    """A recording's transcript as its player shows it (corrections made there included)."""
    try:
        payload = client.get(f"/api/v1/recordings/{uuid}/playback")
    except client.BackendError as exc:
        if exc.status != 404:
            raise
        return []
    return [_cue(seg, start_key, end_key) for seg in payload.get("transcript_segments", [])]


def _standalone_timelines(transcripts: list[dict[str, Any]], start_key: str, end_key: str) -> list[list[dict[str, str]]]:
    """The meeting's standalone transcripts (Transcripts tab), read from their .vtt downloads."""
    timelines: list[list[dict[str, str]]] = []
    for row in transcripts:
        if row.get("source") != "transcript":
            continue
        try:
            body, _ = client.get_file(f"/api/v1/recordings/transcripts/{str(row['transcript'])[2:]}/download")
        except client.BackendError as exc:
            if exc.status != 404:
                raise
            continue
        cues = evidence.parse_vtt(body.decode("utf-8", errors="replace"))
        if cues:
            timelines.append([_cue(cue, start_key, end_key) for cue in cues])
    return timelines


def _summary_block(summary: dict[str, Any]) -> dict[str, Any]:
    items = [
        {"label": sec.get("title") or sec.get("section_type") or "", "summary": sec.get("body") or ""}
        for sec in summary.get("sections", [])
    ]
    return {"total_items": len(items), "overall_summary": _overall(summary), "items": items}


def register_zoom_compat_tools(mcp: FastMCP) -> None:
    """Register the five Zoom-catalog tools the app's HTTP routes can serve."""

    @mcp.tool(
        name="get_meeting_assets",
        description="Retrieve all available assets for a specific Zoom meeting.",
        structured_output=True,
        annotations={"title": "Get Meeting Assets", "readOnlyHint": True},
    )
    async def get_meeting_assets(
        meetingId: Annotated[str, Field(description="The meeting identifier (UUID or numeric meeting number).")] = "",
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            read = _find_meeting(meetingId)
            if read is None:
                return _not_found(meetingId)
            assets = _assets(read)
            summary, recordings = assets["summary"], assets["recordings"]
            recording = recordings[0] if recordings else None
            playable = next((f for f in (recording or {}).get("recording_files", []) if f.get("play_url")), None)
            start = form_start(read)
            overall = _overall(summary) if summary else ""
            spoken = _timeline(recording["uuid"], "start", "end") if recording and recording.get("has_transcript") else []
            if not spoken:
                spoken = next(iter(_standalone_timelines(assets["transcripts"], "start", "end")), [])
            return {
                "meeting_uuid": recording["uuid"] if recording else (summary.get("meeting_uuid") or "" if summary else ""),
                "meeting_number": _int(read["id"]),
                "original_meeting_number": _int(read["id"]),
                "topic": read.get("topic"),
                "start_time": _iso(start),
                "end_time": _end(start, read.get("durationMinutes")),
                "timezone": read.get("timeZone") or "",
                "meeting_type": 8 if read.get("recurring") else 2,
                "original_meeting_type": 8 if read.get("recurring") else 2,
                "occurrence_id": "",
                "deep_url": f"/j/{read['id']}",
                "meeting_summary": {
                    "quick_recap": "",
                    "summary": overall,
                    "next_steps": _lines(plain_text(_section(summary, "next_steps"))) if summary else [],
                    "has_permission": True,
                    "has_summary": summary is not None,
                    "summary_plain_text": _whole_summary(summary, markdown=False) if summary else "",
                    "summary_markdown": _whole_summary(summary, markdown=True) if summary else "",
                    "summary_doc_url": "",
                    "summary_web_url": "",
                },
                "recording": {
                    "processing": False,
                    "play_url": (playable.get("play_url") or "") if playable else "",
                    "preview_url": "",
                    "duration": (recording.get("duration_seconds") or 0) if recording else 0,
                    "cdn_urls": [playable["download_url"]] if playable and playable.get("download_url") else [],
                    "has_permission": True,
                    "has_recording": recording is not None,
                    "transcripts": [],
                    "summaries": [],
                },
                "whiteboards": [],
                "docs": [],
                "agenda_doc": {"doc_id": "", "doc_name": "", "doc_url": ""},
                "meeting_transcript": {
                    "primary_language": "en",
                    "transcript_items": spoken,
                },
                "my_notes": {
                    "file_id": "",
                    "file_link": "",
                    "content_markdown": "",
                    "transcript": {"primary_language": "en", "transcript_items": []},
                },
            }

        return await run(_run)

    @mcp.tool(
        name="get_recording_resource",
        description="Returns the resource information corresponding to the recording.",
        structured_output=True,
        annotations={"title": "Get Recording Resource", "readOnlyHint": True},
    )
    async def get_recording_resource(
        meetingId: Annotated[str, Field(description="The meeting identifier (UUID or numeric meeting number).")] = "",
        types: Annotated[str, Field(description="Comma-separated resource types to include.")] = "",
        raw_passcode: Annotated[str, Field(description="Raw recording passcode.")] = "",
        encode_passcode: Annotated[str, Field(description="URL-encoded recording passcode.")] = "",
        clip_num: Annotated[int, Field(description="Recording clip index.")] = 0,
        play_time: Annotated[int, Field(description="Playback offset in seconds.")] = 0,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            read = _find_meeting(meetingId)
            if read is None:
                return _not_found(meetingId)
            assets = _assets(read)
            summary = assets["summary"]
            transcripts = [
                {"timeline": _timeline(rec["uuid"], "ts", "end_ts")}
                for rec in assets["recordings"] if rec.get("has_transcript")
            ]
            if not any(t["timeline"] for t in transcripts):
                transcripts = [{"timeline": t} for t in _standalone_timelines(assets["transcripts"], "ts", "end_ts")]
            steps = [{"text": line} for line in _lines(plain_text(_section(summary, "next_steps")))] if summary else []
            play_urls = []
            for rec in assets["recordings"]:
                urls = [f["play_url"] for f in rec.get("recording_files", []) if f.get("play_url")]
                if urls:
                    play_urls.append({"urls": urls, "play_time": play_time})
            return {
                "transcripts": transcripts,
                "summaries": [_summary_block(summary)] if summary else [],
                "next_steps": [{"total_items": len(steps), "items": steps}] if steps else [],
                "play_urls": play_urls,
            }

        return await run(_run)

    @mcp.tool(
        name="recordings_list",
        description="Lists the signed-in user's cloud recordings.",
        structured_output=True,
        annotations={"title": "List Cloud Recordings", "readOnlyHint": True},
    )
    async def recordings_list(
        page_size: Annotated[int, Field(description="Number of records per page.")] = 30,
        next_page_token: Annotated[str, Field(description="Pagination cursor from a prior response.")] = "",
        mc: Annotated[str, Field(description="Query metadata flag.")] = "false",
        trash: Annotated[bool, Field(description="List trashed recordings instead of active ones.")] = False,
        from_: Annotated[str, Field(description="Start date (yyyy-mm-dd).")] = "",
        to: Annotated[str, Field(description="End date (yyyy-mm-dd).")] = "",
        trash_type: Annotated[str, Field(description="Type of trashed items to list.")] = "meeting_recordings",
        meeting_id: Annotated[int, Field(description="Filter to a single meeting number.")] = 0,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            limit = _page(page_size, 30)
            first = _page_start(next_page_token)
            if first is None:
                return _bad_token(next_page_token)
            lo, hi = _bound(from_, end_of_day=False), _bound(to, end_of_day=True)
            wanted: str | None = None
            if meeting_id:
                try:
                    wanted = str(client.get(f"/api/v1/meetings/{meeting_id}")["id"])
                except client.BackendError as exc:
                    if exc.status != 404:
                        raise
                    wanted = str(meeting_id)
            rows = recording_rows("trash") if trash else recording_rows("cloud") + recording_rows("local")
            groups: list[tuple[datetime, dict[str, Any]]] = []
            for row in rows:
                began = parse_stamp(row.get("start_time"))
                if lo is not None and (began is None or began < lo):
                    continue
                if hi is not None and (began is None or began > hi):
                    continue
                number = meeting_number_of_recording(client.get(f"/api/v1/recordings/{row['uuid']}"))
                if wanted is not None and number != wanted:
                    continue
                groups.append(
                    (
                        began or datetime.min,
                        {
                            "duration": int((row.get("duration_seconds") or 0) / 60),
                            "id": _int(number) if number else row["id"],
                            "recording_count": len(row.get("recording_files", [])),
                            "start_time": _iso(began),
                            "topic": row.get("topic"),
                            "uuid": row["uuid"],
                            "recording_play_passcode": row.get("password") or "",
                        },
                    )
                )
            groups.sort(key=lambda pair: pair[0], reverse=True)
            total = len(groups)
            page = [group for _, group in groups[first:first + limit]]
            return {
                "from": from_,
                "to": to,
                "next_page_token": _next_token(first, len(page), total),
                "page_count": -(-total // limit),
                "page_size": limit,
                "total_records": total,
                "meetings": page,
            }

        return await run(_run)

    @mcp.tool(
        name="search_meetings",
        description="Search for meetings using query keywords and optional date range filters.",
        structured_output=True,
        annotations={"title": "Search Meetings", "readOnlyHint": True},
    )
    async def search_meetings(
        q: Annotated[str, Field(description="Keyword or phrase to search meeting topics.")] = "",
        meeting_number: Annotated[int, Field(description="Exact meeting number to match.")] = 0,
        from_: Annotated[str, Field(description="Start of the date range (ISO 8601).")] = "",
        to: Annotated[str, Field(description="End of the date range (ISO 8601).")] = "",
        include_zoom_my_notes: Annotated[bool, Field(description="Include the caller's personal notes.")] = False,
        page_size: Annotated[int, Field(description="Max results to return.")] = 50,
        next_page_token: Annotated[str, Field(description="Pagination cursor from a prior response.")] = "",
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            limit = _page(page_size, 50)
            first = _page_start(next_page_token)
            if first is None:
                return _bad_token(next_page_token)
            lo, hi = _bound(from_, end_of_day=False), _bound(to, end_of_day=True)
            needle = q.strip().lower()
            meetings = evidence.my_meetings()
            hits: list[tuple[datetime, dict[str, Any]]] = []
            for read in meetings:
                start = form_start(read)
                if needle and needle not in f"{read.get('topic') or ''}\n{read.get('description') or ''}".lower():
                    continue
                if meeting_number and str(read["id"]) != str(meeting_number):
                    continue
                if lo is not None and (start is None or start < lo):
                    continue
                if hi is not None and (start is None or start > hi):
                    continue
                hits.append((start or datetime.min, read))
            hits.sort(key=lambda pair: pair[0], reverse=True)
            page = [read for _, read in hits[first:first + limit]]
            more = _next_token(first, len(page), len(hits))
            if not page:
                return {"next_page_token": "", "page_size": limit, "from_server": True, "meetings": []}

            me = current_profile()
            now = backend_now()
            directory = {me.get("id"): me.get("email") or ""}
            for user in client.get("/api/v1/employees", params={"q": "", "limit": 100}) or []:
                directory[user.get("id")] = user.get("email") or ""
            recording_of: dict[str, str] = {}
            transcript_of: set[str] = set()
            for view in ("cloud", "local"):
                for row in recording_rows(view):
                    number = meeting_number_of_recording(client.get(f"/api/v1/recordings/{row['uuid']}"))
                    if number:
                        recording_of.setdefault(number, row["uuid"])
                        if row.get("has_transcript"):
                            transcript_of.add(number)
            for row in transcript_rows(False):
                if row.get("source") == "transcript":
                    match = evidence.meeting_transcribed_at(row.get("name"), parse_stamp(row.get("generated_at")), meetings)
                    if match is not None:
                        transcript_of.add(str(match["id"]))
            summary_of: set[str] = set()
            for row in summary_rows(False):
                detail = client.get(f"/api/v1/summaries/{row['id']}")
                match = evidence.meeting_started_at(detail.get("topic"), parse_stamp(detail.get("started_at")), meetings)
                if match is not None:
                    summary_of.add(str(match["id"]))

            out = []
            for read in page:
                number = str(read["id"])
                start = form_start(read)
                attendees = [
                    {"user_name": p.get("display_name"), "email": directory.get(p.get("user_id"), "")}
                    for p in client.get(f"/api/v1/meetings/{number}/participants") or []
                ]
                kind = "RECURRING_MEETING" if read.get("recurring") else "ONE_TIME_MEETING"
                out.append(
                    {
                        "meeting_uuid": recording_of.get(number, ""),
                        "meeting_number": _int(number),
                        "original_meeting_number": _int(number),
                        "master_event_id": "",
                        "join_url": f"/j/{number}",
                        "meeting_category": "history" if start is not None and start < now else "scheduled_upcoming",
                        "topic": read.get("topic"),
                        "meeting_type": kind,
                        "original_meeting_type": kind,
                        "schedule_start_time": _iso(start),
                        "schedule_end_time": _end(start, read.get("durationMinutes")),
                        "meeting_start_time": _iso(start),
                        "meeting_end_time": _end(start, read.get("durationMinutes")),
                        "host_name": me.get("display_name") or "",
                        "host_email": me.get("email") or "",
                        "attendees": attendees,
                        "attendee_size": len(attendees),
                        "panelist": [],
                        "recurrence": 1 if read.get("recurring") else 0,
                        "occurrence_time": 0,
                        "meeting_roles": ["host"],
                        "has_summary": number in summary_of,
                        "has_summary_permission": True,
                        "has_transcript": number in transcript_of,
                        "has_transcript_permission": True,
                        "has_recording": number in recording_of,
                        "is_zoomevents": False,
                        "has_external_user": False,
                        "guests_can_see_other_guests": True,
                        "guests_can_invite_others": False,
                        "relevance_score": 1.0,
                    }
                )
            return {"next_page_token": more, "page_size": limit, "from_server": True, "meetings": out}

        return await run(_run)

    @mcp.tool(
        name="search_zoom",
        description="Search across Zoom chats and docs.",
        structured_output=True,
        annotations={"title": "Search Zoom", "readOnlyHint": True},
    )
    async def search_zoom(
        search_entities: Annotated[
            list[dict[str, Any]],
            Field(description="Source types to search (each discriminated by `entity_type`: `chat` | `zoom_doc`)."),
        ] = [],
        query: Annotated[str, Field(description="Keyword or phrase to search across the selected sources.")] = "",
        page_size: Annotated[int, Field(description="Maximum number of results to return.")] = 10,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            limit = _page(page_size, 10, hi=100)
            entities = [e for e in search_entities or [] if isinstance(e, dict) and e.get("entity_type")]
            chat = next((e for e in entities if e["entity_type"] == "chat"), None)
            if entities and chat is None:
                return {"data": []}  # zoom_doc only: the app has no Docs route
            filters = (chat or {}).get("filters") or {}
            sessions = {str(s) for s in filters.get("hsession_ids") or []}
            names = {str(n).strip().casefold() for n in filters.get("channel_names") or []}
            lo = _bound(str(filters.get("from") or ""), end_of_day=False)
            hi = _bound(str(filters.get("to") or ""), end_of_day=True)
            needle = (query or "").strip().lower()
            channels: list[tuple[str, dict[str, Any]]] = []
            for read in evidence.my_meetings():
                number = str(read["id"])
                if sessions and number not in sessions:
                    continue
                if names and str(read.get("topic") or "").strip().casefold() not in names:
                    continue
                messages = []
                for m in client.get(f"/api/v1/meetings/{number}/messages") or []:
                    sent = parse_stamp(m.get("sent_at"))
                    if m.get("deleted_at") is not None or (needle and needle not in str(m.get("body") or "").lower()):
                        continue
                    if (lo is not None and (sent is None or sent < lo)) or (hi is not None and (sent is None or sent > hi)):
                        continue
                    messages.append(m)
                if not messages:
                    continue
                messages.sort(key=lambda m: str(m.get("sent_at") or ""), reverse=True)
                channels.append(
                    (
                        str(messages[0].get("sent_at") or ""),
                        {
                            "entity_type": "chat",
                            "hsession_id": number,
                            "channel_name": read.get("topic") or f"Meeting {number}",
                            "message_list": [
                                {
                                    "message_id": str(m["id"]),
                                    "thread_id": str(m["parent_id"]) if m.get("parent_id") else "",
                                    "message": m.get("body") or "",
                                    "send_user": m.get("sender_name") or "",
                                    "created_time": _iso(parse_stamp(m.get("sent_at"))),
                                    "modified_time": _iso(parse_stamp(m.get("edited_at") or m.get("sent_at"))),
                                    "comments": [],
                                }
                                for m in messages
                            ],
                        },
                    )
                )
            channels.sort(key=lambda pair: pair[0], reverse=True)
            return {"data": [channel for _, channel in channels[:limit]]}

        return await run(_run)
