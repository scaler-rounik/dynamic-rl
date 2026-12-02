"""Linking a meeting to what was captured from it: summaries, recordings, transcripts.

The app stores those links, but its routes expose only one of them: the recording detail
carries the meeting number (``meeting_id_display``). A summary and a standalone transcript
come back with the meeting's topic and a time, nothing else — which is also all the web UI
shows, so a user finds "the summary of the 16 June Nexus Review" by topic and date. The
helpers here do the same and say so: every link carries ``linked_by``, either
``'recording.meeting_id'`` (the backend's own link) or ``'topic+time'`` (matched here).
A ``topic+time`` link is only reported when exactly one meeting fits.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from zoom_mcp import client
from zoom_mcp.superset_tools._common import (
    form_start,
    meeting_number_of_recording,
    parse_stamp,
    recording_rows,
    summary_rows,
    transcript_rows,
)

# A summary starts within seconds of its meeting; a recording at the scheduled minute.
_START_WINDOW = timedelta(minutes=15)
# A transcript is generated after the meeting ends; allow for processing time.
_TRANSCRIPT_LAG = timedelta(hours=3)


def _same_topic(a: Any, b: Any) -> bool:
    return str(a or "").strip().casefold() == str(b or "").strip().casefold()


def my_meetings() -> list[dict[str, Any]]:
    """Every meeting the signed-in user hosts and has not trashed (GET /api/v1/meetings)."""
    return client.get("/api/v1/meetings") or []


def _unique(candidates: list[tuple[float, dict[str, Any]]]) -> dict[str, Any] | None:
    """The single best candidate, or None when there is none or the best is tied."""
    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0])
    if len(candidates) > 1 and candidates[0][0] == candidates[1][0]:
        return None
    return candidates[0][1]


def meeting_started_at(topic: Any, started: datetime | None, meetings: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The one meeting with this topic whose scheduled start is within 15 minutes of ``started``."""
    if started is None:
        return None
    found: list[tuple[float, dict[str, Any]]] = []
    for meeting in meetings:
        start = form_start(meeting)
        if start is None or not _same_topic(meeting.get("topic"), topic):
            continue
        gap = abs((started - start).total_seconds())
        if gap <= _START_WINDOW.total_seconds():
            found.append((gap, meeting))
    return _unique(found)


def meeting_transcribed_at(topic: Any, generated: datetime | None, meetings: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The one meeting with this topic that ended shortly before ``generated``."""
    if generated is None:
        return None
    found: list[tuple[float, dict[str, Any]]] = []
    for meeting in meetings:
        start = form_start(meeting)
        if start is None or not _same_topic(meeting.get("topic"), topic):
            continue
        latest = start + timedelta(minutes=int(meeting.get("durationMinutes") or 0)) + _TRANSCRIPT_LAG
        if start <= generated <= latest:
            found.append(((generated - start).total_seconds(), meeting))
    return _unique(found)


def meeting_ref(meeting: dict[str, Any] | None, linked_by: str) -> dict[str, Any] | None:
    """How a summary / recording / transcript row points at its meeting."""
    if meeting is None:
        return None
    start = form_start(meeting)
    return {
        "meeting_id": str(meeting["id"]),
        "topic": meeting.get("topic"),
        "start_time": start.isoformat() if start else None,
        "linked_by": linked_by,
    }


def meeting_of_recording(detail: dict[str, Any], meetings: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The meeting a recording belongs to, from the recording detail's own meeting number."""
    number = meeting_number_of_recording(detail)
    if number is None:
        return None
    meeting = next((m for m in meetings if str(m["id"]) == number), None)
    if meeting is None:
        return {"meeting_id": number, "topic": None, "start_time": None, "linked_by": "recording.meeting_id"}
    return meeting_ref(meeting, "recording.meeting_id")


def evidence_for_meeting(read: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Summaries, recordings and transcripts that belong to one of the user's meetings."""
    number = str(read["id"])
    start = form_start(read)
    scope = [read]

    summaries: list[dict[str, Any]] = []
    for row in summary_rows(False):
        if not _same_topic(row.get("topic"), read.get("topic")) or start is None:
            continue
        created = parse_stamp(row.get("created_at"))
        if created is None or not (start - _START_WINDOW <= created <= start + timedelta(days=2)):
            continue
        detail = client.get(f"/api/v1/summaries/{row['id']}")
        if meeting_started_at(detail.get("topic"), parse_stamp(detail.get("started_at")), scope) is None:
            continue
        summaries.append(
            {
                "summary_id": detail["id"],
                "topic": detail.get("topic"),
                "started_at": detail.get("started_at"),
                "section_types": [s.get("section_type") for s in detail.get("sections", [])],
                "linked_by": "topic+time",
            }
        )

    recordings: list[dict[str, Any]] = []
    recording_uuids: set[str] = set()
    for view in ("cloud", "local", "shared"):
        for row in recording_rows(view):
            began = parse_stamp(row.get("start_time"))
            if start is None or began is None or abs(began - start) > _START_WINDOW:
                continue
            detail = client.get(f"/api/v1/recordings/{row['uuid']}")
            if meeting_number_of_recording(detail) != number:
                continue
            recording_uuids.add(detail["uuid"])
            recordings.append(
                {
                    "recording": detail["uuid"],
                    "recording_id": detail["id"],
                    "topic": detail.get("topic"),
                    "name": detail.get("name"),
                    "view": view,
                    "start_time": detail.get("start_time"),
                    "duration_seconds": detail.get("duration_seconds"),
                    "has_transcript": bool(detail.get("has_transcript")),
                    "linked_by": "recording.meeting_id",
                }
            )

    transcripts: list[dict[str, Any]] = []
    for row in transcript_rows(False):
        if row.get("source") == "recording":
            if row.get("uuid") not in recording_uuids:
                continue
            linked_by = "recording.meeting_id"
        else:
            if meeting_transcribed_at(row.get("name"), parse_stamp(row.get("generated_at")), scope) is None:
                continue
            linked_by = "topic+time"
        transcripts.append(
            {
                "transcript": row["id"],
                "source": row.get("source"),
                "name": row.get("name"),
                "generated_at": row.get("generated_at"),
                "linked_by": linked_by,
            }
        )
    return {"summaries": summaries, "recordings": recordings, "transcripts": transcripts}


# ── WEBVTT ───────────────────────────────────────────────────────────────────
_VTT_TIME = re.compile(r"(\d+):(\d{2}):(\d{2})\.(\d{3})\s*-->\s*(\d+):(\d{2}):(\d{2})\.(\d{3})")


def parse_vtt(text: str) -> list[dict[str, Any]]:
    """Cues of a transcript file, read the way the app's own player reads them
    (``backend/app/api/recordings.py`` _parse_vtt_segments): 'Name: text' gives the speaker."""
    lines = text.splitlines()
    cues: list[dict[str, Any]] = []
    i = 0
    while i < len(lines):
        match = _VTT_TIME.match(lines[i].strip())
        if not match:
            i += 1
            continue
        h1, m1, s1, ms1, h2, m2, s2, ms2 = (int(g) for g in match.groups())
        i += 1
        parts: list[str] = []
        while i < len(lines) and lines[i].strip():
            parts.append(lines[i].strip())
            i += 1
        body = " ".join(parts).strip()
        speaker: str | None = None
        if ": " in body:
            head, _, tail = body.partition(": ")
            if head and len(head) <= 60:
                speaker, body = head.strip(), tail
        cues.append(
            {
                "index": len(cues),
                "start_seconds": h1 * 3600 + m1 * 60 + s1 + ms1 / 1000.0,
                "end_seconds": h2 * 3600 + m2 * 60 + s2 + ms2 / 1000.0,
                "speaker": speaker,
                "text": body,
            }
        )
    return cues
