"""Zoom Meetings tools: get_meeting_assets, search_meetings.

Backed by the local meetings/summaries/recordings/transcripts/whiteboards/notes
tables. Response shapes mirror Zoom's published outputSchema field-for-field;
fields the local DB cannot supply are returned empty/false per the schema.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field
from sqlalchemy.orm import Session

from zoom_mcp.db import (
    Meeting,
    MeetingParticipant,
    Note,
    Recording,
    RecordingFile,
    Summary,
    Transcript,
    User,
    Whiteboard,
    get_db,
    resolve_meeting,
)
from zoom_mcp.tools._helpers import (
    as_int,
    clamp_page_size,
    enrich_response,
    end_time,
    to_iso,
    zoom_error,
)

# Zoom numeric meeting_type codes (used by get_meeting_assets).
_TYPE_TO_INT = {"instant": 1, "scheduled": 2, "recurring_no_fixed": 3, "pmi": 4, "recurring": 8}

# Zoom string meeting_type enum (used by search_meetings — different from the int codes above).
_TYPE_TO_STR = {
    "instant": "INSTANT_MEETING",
    "scheduled": "ONE_TIME_MEETING",
    "recurring": "RECURRING_MEETING",
    "recurring_no_fixed": "NO_FIXED_MEETING",
    "no_fixed": "NO_FIXED_MEETING",
    "pmi": "PMI_MEETING",
}


def _type_int(type_str: str | None) -> int:
    return _TYPE_TO_INT.get((type_str or "").lower(), 2)


def _type_str(type_str: str | None) -> str:
    """Map local Meeting.type to Zoom's search_meetings meeting_type enum."""
    return _TYPE_TO_STR.get((type_str or "").lower(), "ONE_TIME_MEETING")


def _category(start: datetime | None) -> str:
    """Zoom meeting_category enum: past meetings are history, future are upcoming."""
    if start is None:
        return "scheduled_upcoming"
    return "history" if start < datetime.now() else "scheduled_upcoming"


def _next_steps_list(text: str | None) -> list[str]:
    if not text:
        return []
    return [line.strip("-• \t") for line in text.splitlines() if line.strip()]


def register_meeting_tools(mcp: FastMCP) -> None:
    """Register the 2 Zoom Meetings tools."""

    @mcp.tool(
        name="get_meeting_assets",
        description=(
            "Retrieve all available assets for a specific Zoom meeting, including the meeting "
            "summary, cloud recording, whiteboards, Zoom Docs, and the meeting's agenda document."
        ),
        structured_output=True,
        annotations={"readOnlyHint": True},
    )
    async def get_meeting_assets(
        meetingId: Annotated[str, Field(description="The meeting identifier (UUID or numeric meeting number).")] = "",
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            with get_db() as db:
                meeting = resolve_meeting(db, meetingId)
                if meeting is None:
                    return zoom_error(f"Meeting '{meetingId}' not found.", "not_found")
                return _build_meeting_assets(db, meeting)

        result = await asyncio.to_thread(_run)
        return enrich_response(result)

    @mcp.tool(
        name="search_meetings",
        description=(
            "Search for meetings using query keywords and optional date range filters. Returns "
            "paginated results with meeting details including topic, host, attendees, and "
            "availability of transcripts, summaries, or recordings."
        ),
        structured_output=True,
        annotations={"readOnlyHint": True},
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
            limit = clamp_page_size(page_size, 50)
            with get_db() as db:
                query = db.query(Meeting).filter(Meeting.deleted_at.is_(None))
                if q:
                    query = query.filter(Meeting.topic.ilike(f"%{q}%"))
                if meeting_number:
                    query = query.filter(Meeting.meeting_id == str(meeting_number))
                if from_:
                    query = query.filter(Meeting.start_time >= from_)
                if to:
                    query = query.filter(Meeting.start_time <= to)
                rows = query.order_by(Meeting.start_time.desc()).limit(limit).all()
                meetings = [_build_search_row(db, m) for m in rows]
                return {
                    "next_page_token": "",
                    "page_size": limit,
                    "from_server": True,
                    "meetings": meetings,
                }

        result = await asyncio.to_thread(_run)
        return enrich_response(result)


def _build_meeting_assets(db: Session, m: Any) -> dict[str, Any]:
    summary = (
        db.query(Summary)
        .filter(Summary.meeting_id == m.id, Summary.in_trash == 0)
        .first()
    )
    recording = (
        db.query(Recording)
        .filter(Recording.meeting_id == m.id, Recording.in_trash == 0)
        .first()
    )
    rec_file = None
    if recording is not None:
        rec_file = (
            db.query(RecordingFile)
            .filter(RecordingFile.recording_id == recording.id, RecordingFile.in_trash == 0)
            .first()
        )
    whiteboards = (
        db.query(Whiteboard)
        .filter(Whiteboard.meeting_id == m.id, Whiteboard.in_trash == 0)
        .all()
    )
    transcript = (
        db.query(Transcript)
        .filter(Transcript.meeting_id == m.id, Transcript.in_trash == 0)
        .first()
    )
    my_note = (
        db.query(Note)
        .filter(Note.meeting_id == m.id, Note.is_my_note == 1, Note.in_trash == 0)
        .first()
    )

    summary_obj = {
        "quick_recap": "",
        "summary": (summary.summary_text or "") if summary else "",
        "next_steps": _next_steps_list(summary.next_steps if summary else None),
        "has_permission": True,
        "has_summary": summary is not None,
        "summary_plain_text": (summary.summary_text or "") if summary else "",
        "summary_markdown": (summary.summary_text or "") if summary else "",
        "summary_doc_url": "",
        "summary_web_url": "",
    }
    recording_obj = {
        "processing": False,
        "play_url": (rec_file.play_url or "") if rec_file else "",
        "preview_url": "",
        "duration": recording.duration_seconds or 0 if recording else 0,
        "cdn_urls": [rec_file.download_url] if rec_file and rec_file.download_url else [],
        "has_permission": True,
        "has_recording": recording is not None,
        "transcripts": [],
        "summaries": [],
    }
    transcript_obj = {
        "primary_language": (transcript.language if transcript else "en"),
        "transcript_items": [],
    }
    my_notes_obj = {
        "file_id": str(my_note.id) if my_note else "",
        "file_link": "",
        "content_markdown": (my_note.content_json or "") if my_note else "",
        "transcript": {"primary_language": "en", "transcript_items": []},
    }

    return {
        "meeting_uuid": recording.uuid if recording else (summary.meeting_uuid if summary else ""),
        "meeting_number": as_int(m.meeting_id),
        "original_meeting_number": as_int(m.meeting_id),
        "topic": m.topic,
        "start_time": to_iso(m.start_time),
        "end_time": end_time(m.start_time, m.duration_minutes),
        "timezone": m.time_zone or "",
        "meeting_type": _type_int(m.type),
        "original_meeting_type": _type_int(m.type),
        "occurrence_id": "",
        "deep_url": m.join_url or "",
        "meeting_summary": summary_obj,
        "recording": recording_obj,
        "whiteboards": [
            {
                "whiteboard_id": str(w.id),
                "whiteboard_name": w.name,
                "whiteboard_url": w.storage_url or "",
                "source": 1,
            }
            for w in whiteboards
        ],
        "docs": [],
        "agenda_doc": {"doc_id": "", "doc_name": "", "doc_url": ""},
        "meeting_transcript": transcript_obj,
        "my_notes": my_notes_obj,
    }


def _build_search_row(db: Session, m: Any) -> dict[str, Any]:
    host = db.query(User).filter(User.id == m.host_id).first()
    participants = (
        db.query(MeetingParticipant).filter(MeetingParticipant.meeting_id == m.id).all()
    )
    attendees = [
        {"user_name": p.display_name, "email": p.email or ""} for p in participants
    ]
    has_summary = (
        db.query(Summary).filter(Summary.meeting_id == m.id, Summary.in_trash == 0).first()
        is not None
    )
    has_transcript = (
        db.query(Transcript)
        .filter(Transcript.meeting_id == m.id, Transcript.in_trash == 0)
        .first()
        is not None
    )
    recording = (
        db.query(Recording)
        .filter(Recording.meeting_id == m.id, Recording.in_trash == 0)
        .first()
    )

    return {
        "meeting_uuid": recording.uuid if recording else "",
        "meeting_number": as_int(m.meeting_id),
        "original_meeting_number": as_int(m.meeting_id),
        "master_event_id": "",
        "join_url": m.join_url or "",
        "meeting_category": _category(m.start_time),
        "topic": m.topic,
        "meeting_type": _type_str(m.type),
        "original_meeting_type": _type_str(m.type),
        "schedule_start_time": to_iso(m.start_time),
        "schedule_end_time": end_time(m.start_time, m.duration_minutes),
        "meeting_start_time": to_iso(m.start_time),
        "meeting_end_time": end_time(m.start_time, m.duration_minutes),
        "host_name": host.display_name if host else "",
        "host_email": host.email if host else "",
        "attendees": attendees,
        "attendee_size": len(attendees),
        "panelist": [],
        "recurrence": 1 if m.is_recurring else 0,
        "occurrence_time": 0,
        "meeting_roles": ["host"] if host else [],
        "has_summary": has_summary,
        "has_summary_permission": True,
        "has_transcript": has_transcript,
        "has_transcript_permission": True,
        "has_recording": recording is not None,
        "is_zoomevents": False,
        "has_external_user": False,
        "guests_can_see_other_guests": True,
        "guests_can_invite_others": False,
        "relevance_score": 1.0,
    }
