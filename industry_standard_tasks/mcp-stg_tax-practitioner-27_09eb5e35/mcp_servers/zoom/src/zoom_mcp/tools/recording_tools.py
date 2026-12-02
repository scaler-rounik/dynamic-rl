"""Zoom Recordings tools: get_recording_resource, recordings_list.

Backed by the local recordings / recording_files / transcripts / summaries
tables. Response shapes mirror Zoom's published outputSchema.
"""

from __future__ import annotations

import asyncio
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field
from sqlalchemy.orm import Session

from zoom_mcp.db import (
    Recording,
    RecordingFile,
    Summary,
    SummarySection,
    Transcript,
    get_db,
    resolve_meeting,
    resolve_user_id,
)
from zoom_mcp.tools._helpers import (
    clamp_page_size,
    enrich_response,
    to_iso,
    zoom_error,
)


def _next_steps_items(text: str | None) -> list[dict[str, str]]:
    if not text:
        return []
    return [{"text": line.strip("-• \t")} for line in text.splitlines() if line.strip()]


def register_recording_tools(mcp: FastMCP) -> None:
    """Register the 2 Zoom Recordings tools."""

    @mcp.tool(
        name="get_recording_resource",
        description=(
            "Returns the resource information corresponding to the recording, such as transcript, "
            "summary, next step, and the corresponding playback link."
        ),
        structured_output=True,
        annotations={"readOnlyHint": True},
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
            with get_db() as db:
                meeting = resolve_meeting(db, meetingId)
                if meeting is None:
                    return zoom_error(f"Meeting '{meetingId}' not found.", "not_found")
                return _build_recording_resource(db, meeting.id, play_time)

        result = await asyncio.to_thread(_run)
        return enrich_response(result)

    @mcp.tool(
        name="recordings_list",
        description=(
            "Lists all cloud recordings for a user.  For user-level apps, pass the `me` value "
            "instead of the `userId` parameter."
        ),
        structured_output=True,
        annotations={"readOnlyHint": True},
    )
    async def recordings_list(
        userId: Annotated[str, Field(description="The user id, or the literal `me`.")] = "",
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
            limit = clamp_page_size(page_size, 30)
            uid = resolve_user_id(userId)
            with get_db() as db:
                query = db.query(Recording).filter(
                    Recording.host_id == uid,
                    Recording.in_trash == (1 if trash else 0),
                )
                if from_:
                    query = query.filter(Recording.start_time >= from_)
                if to:
                    query = query.filter(Recording.start_time <= to)
                if meeting_id:
                    query = query.filter(Recording.meeting_id == meeting_id)
                total = query.count()
                rows = query.order_by(Recording.start_time.desc()).limit(limit).all()
                meetings = [_build_recording_group(db, r) for r in rows]
                return {
                    "from": from_,
                    "to": to,
                    "next_page_token": "",
                    "page_count": 1 if total else 0,
                    "page_size": limit,
                    "total_records": total,
                    "meetings": meetings,
                }

        result = await asyncio.to_thread(_run)
        return enrich_response(result)


def _build_recording_resource(db: Session, meeting_id: int, play_time: int) -> dict[str, Any]:
    recordings = (
        db.query(Recording)
        .filter(Recording.meeting_id == meeting_id, Recording.in_trash == 0)
        .all()
    )
    transcripts: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []
    next_steps: list[dict[str, Any]] = []
    play_urls: list[dict[str, Any]] = []

    for std in db.query(Transcript).filter(Transcript.meeting_id == meeting_id).all():
        transcripts.append({"timeline": []})

    summary = (
        db.query(Summary).filter(Summary.meeting_id == meeting_id, Summary.in_trash == 0).first()
    )
    if summary is not None:
        sections = (
            db.query(SummarySection)
            .filter(SummarySection.summary_id == summary.id)
            .order_by(SummarySection.order_index)
            .all()
        )
        items = [{"label": s.title or s.section_type, "summary": s.body or ""} for s in sections]
        summaries.append(
            {
                "total_items": len(items),
                "overall_summary": summary.summary_text or "",
                "items": items,
            }
        )
        ns_items = _next_steps_items(summary.next_steps)
        if ns_items:
            next_steps.append({"total_items": len(ns_items), "items": ns_items})

    for rec in recordings:
        urls = [
            f.play_url
            for f in db.query(RecordingFile)
            .filter(RecordingFile.recording_id == rec.id, RecordingFile.in_trash == 0)
            .all()
            if f.play_url
        ]
        if urls:
            play_urls.append({"urls": urls, "play_time": play_time})

    return {
        "transcripts": transcripts,
        "summaries": summaries,
        "next_steps": next_steps,
        "play_urls": play_urls,
    }


def _build_recording_group(db: Session, rec: Any) -> dict[str, Any]:
    recording_count = (
        db.query(RecordingFile).filter(RecordingFile.recording_id == rec.id).count()
    )
    return {
        "duration": int((rec.duration_seconds or 0) / 60),
        "id": rec.meeting_id if rec.meeting_id is not None else rec.id,
        "recording_count": recording_count,
        "start_time": to_iso(rec.start_time),
        "topic": rec.topic,
        "uuid": rec.uuid,
        "recording_play_passcode": rec.password or "",
    }
