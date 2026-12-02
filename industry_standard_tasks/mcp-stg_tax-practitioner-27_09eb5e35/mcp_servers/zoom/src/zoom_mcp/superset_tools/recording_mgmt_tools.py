"""Recordings and transcripts: read them (details, transcript, chat log, the video file),
rename, trash / recover / delete, shared-with-me, transcript segment edits.

Backed by ``/api/v1/recordings…`` — the routes the Recordings pages and the recording player
call. Nothing here reads a database: ids are resolved through the list and detail routes.
"""

from __future__ import annotations

import base64
import hashlib
import re
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from zoom_mcp import client
from zoom_mcp.superset_tools import _evidence as evidence
from zoom_mcp.superset_tools._common import (
    fail,
    mutating,
    parse_stamp,
    recording_rows,
    resolve_recording,
    ro,
    run,
    transcript_ids,
    transcript_rows,
)

RecordingView = Literal["cloud", "local", "shared", "trash"]
TranscriptFormat = Literal["segments", "vtt"]
_MAX_CHUNK = 8 * 1024 * 1024
# One answer of the video tool by default: 16 KiB of file, about 22,000 characters of base64.
# (It was 1 MiB — 1.4 million characters in one result — until the default was made a size a
# caller can take in; max_bytes still goes up to 8 MiB for a caller who wants the file fast.)
_DEFAULT_CHUNK = 16 * 1024


def _file_view(f: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": f["id"],
        "file_type": f.get("file_type"),
        "recording_type": f.get("recording_type"),
        "size_bytes": f.get("file_size_bytes"),
        "status": f.get("status"),
    }


def _recording_view(rec: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": rec["id"],
        "uuid": rec["uuid"],
        "topic": rec["topic"],
        "name": rec["name"],
        "storage_type": rec["storage_type"],
        "start_time": rec.get("start_time"),
        "duration_seconds": rec.get("duration_seconds"),
        "host_name": rec.get("host_name"),
        "has_transcript": rec.get("has_transcript"),
        "in_trash": rec.get("in_trash"),
        "trashed_at": rec.get("trashed_at"),
        "files": [_file_view(f) for f in rec.get("recording_files", [])],
    }


def _recording_ids(refs: list[str]) -> list[dict[str, Any]]:
    """Recording uuids / numeric ids -> resolved recordings, rejecting unknown ones up front."""
    return [resolve_recording(ref) for ref in refs]


def _transcript_state(ids: list[str]) -> list[dict[str, Any]]:
    """Where the given transcripts are now, according to the Transcripts tab and its trash."""
    active = {t["id"]: t for t in transcript_rows(False)}
    trashed = {t["id"]: t for t in transcript_rows(True)}
    out = []
    for tid in ids:
        row = active.get(tid) or trashed.get(tid)
        out.append(
            {
                "id": tid,
                "name": row.get("name") if row else None,
                "state": "active" if tid in active else "trash" if tid in trashed else "permanently_deleted",
            }
        )
    return out


def _segments(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "index": i,
            "start_seconds": seg["start_seconds"],
            "end_seconds": seg["end_seconds"],
            "speaker": seg.get("speaker"),
            "text": seg["text"],
        }
        for i, seg in enumerate(payload.get("transcript_segments", []))
    ]


def _chat(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {"timestamp": m.get("timestamp"), "sender_name": m.get("sender_name"), "text": m.get("text")}
        for m in payload.get("chat_messages", [])
    ]


def _unaffected(requested: list[str], done: list[Any], what: str, hint: str | None = None) -> None:
    if not done:
        raise fail(
            f"None of the given ids could be {what}: {requested}. "
            + (hint or "They may be in the wrong state (already trashed / not in the trash) or not yours.")
        )


def register_recording_mgmt_tools(mcp: FastMCP) -> None:
    """Register recording and transcript management tools."""

    @mcp.tool(
        name="list_recordings",
        description=(
            "List recordings in one of the Recordings tabs, newest first: view='cloud' (default) "
            "or 'local' for your own recordings, 'shared' for recordings other people shared with "
            "you, 'trash' for your trashed recordings. Each row has numeric 'id' and 'uuid' (both "
            "accepted by the other recording tools), topic, name, start_time, duration, "
            "has_transcript, files and 'meeting' — the meeting it was recorded in (11-digit "
            "meeting_id, the app's own link). Many recordings share a topic, so pick by date. "
            "Read one with get_recording, its words with get_recording_transcript."
        ),
        structured_output=True,
        annotations=ro("List Recordings"),
    )
    async def list_recordings(
        view: Annotated[RecordingView, Field(description="'cloud', 'local', 'shared' or 'trash'.")] = "cloud",
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            meetings = evidence.my_meetings()
            rows = []
            for item in recording_rows(view):
                detail = client.get(f"/api/v1/recordings/{item['uuid']}")
                rows.append({**_recording_view(detail), "meeting": evidence.meeting_of_recording(detail, meetings)})
            return {"view": view, "total": len(rows), "recordings": rows}

        return await run(_run)

    @mcp.tool(
        name="get_recording",
        description=(
            "Get one recording you own or that was shared with you: topic, name, start time, "
            "duration, total size, its files (video, audio, transcript), share link and passcode, "
            "trash state, and 'meeting' — the meeting it was recorded in (11-digit meeting_id). "
            "recording is its uuid (e.g. 'rec-pit-001') or numeric id. Its words are in "
            "get_recording_transcript, its video file in download_recording_video."
        ),
        structured_output=True,
        annotations=ro("Get Recording"),
    )
    async def get_recording(
        recording: Annotated[str, Field(description="Recording uuid or numeric id.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            rec = resolve_recording(recording)
            return {
                **_recording_view(rec),
                "total_size_bytes": rec.get("total_size_bytes"),
                "share_url": rec.get("share_url"),
                "passcode": rec.get("password"),
                "meeting": evidence.meeting_of_recording(rec, evidence.my_meetings()),
            }

        return await run(_run)

    @mcp.tool(
        name="get_recording_transcript",
        description=(
            "Read what was said in a recording, as its player page shows it: an ordered list of "
            "transcript segments, each with its 0-based 'index' (needed by "
            "edit_transcript_segment), start and end seconds, speaker and text (including any "
            "earlier edits), plus the meeting chat captured with the recording ('chat_messages': "
            "timestamp, sender_name, text). recording is its uuid or numeric id. A long "
            "transcript can be read in parts with from_seconds / to_seconds (segments that start "
            "in that range); 'segment_count' is always the whole transcript's."
        ),
        structured_output=True,
        annotations=ro("Get Recording Transcript"),
    )
    async def get_recording_transcript(
        recording: Annotated[str, Field(description="Recording uuid or numeric id.")],
        from_seconds: Annotated[float | None, Field(description="Only segments starting at or after this second.", ge=0)] = None,
        to_seconds: Annotated[float | None, Field(description="Only segments starting before this second.", ge=0)] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            info = resolve_recording(recording)
            payload = client.get(
                f"/api/v1/recordings/{info['uuid']}/playback",
                not_found=f"Recording {info['uuid']} is not available to you.",
            )
            segments = _segments(payload)
            total = len(segments)
            if from_seconds is not None:
                segments = [seg for seg in segments if seg["start_seconds"] >= from_seconds]
            if to_seconds is not None:
                segments = [seg for seg in segments if seg["start_seconds"] < to_seconds]
            return {
                "id": info["id"],
                "uuid": info["uuid"],
                "topic": info.get("topic"),
                "start_time": info.get("start_time"),
                "segment_count": total,
                "returned": len(segments),
                "speakers": sorted({seg["speaker"] for seg in segments if seg["speaker"]}),
                "segments": segments,
                "chat_messages": _chat(payload),
            }

        return await run(_run)

    @mcp.tool(
        name="rename_recording",
        description=(
            "Rename a recording you own. topic changes the recording's topic (the heading on its "
            "page); name changes the display name of the recording itself (a separate field, "
            "e.g. 'Recording 1'). Pass either or both; each is trimmed, must not be empty and may "
            "be at most 255 characters. recording is its uuid or numeric id."
        ),
        structured_output=True,
        annotations=mutating("Rename Recording"),
    )
    async def rename_recording(
        recording: Annotated[str, Field(description="Recording uuid or numeric id.")],
        topic: Annotated[str | None, Field(description="New topic (1-255 characters).")] = None,
        name: Annotated[str | None, Field(description="New recording name (1-255 characters).")] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            if topic is None and name is None:
                raise fail("Nothing to change: pass topic and/or name.")
            body: dict[str, str] = {}
            for arg, value in (("topic", topic), ("name", name)):
                if value is None:
                    continue
                text = value.strip()
                if not text:
                    raise fail(f"{arg} must not be empty.")
                if len(text) > 255:
                    raise fail(f"{arg} is too long (maximum 255 characters).")
                body[arg] = text
            info = resolve_recording(recording)
            rec = client.patch(
                f"/api/v1/recordings/{info['uuid']}",
                body,
                not_found=f"Recording {info['uuid']} is not one of your recordings.",
            )
            return _recording_view(rec)

        return await run(_run)

    @mcp.tool(
        name="trash_recordings",
        description=(
            "Move one or more of your recordings to the trash ('Delete' on a recording). They "
            "stay recoverable with recover_recordings for 30 days. recordings are uuids or "
            "numeric ids; ones that are already trashed or not yours are skipped and reported "
            "under 'not_changed'."
        ),
        structured_output=True,
        annotations=mutating("Trash Recordings"),
    )
    async def trash_recordings(
        recordings: Annotated[list[str], Field(description="Recording uuids or numeric ids.", min_length=1)],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            targets = _recording_ids(recordings)
            done = client.post("/api/v1/recordings/trash", {"recording_ids": [t["id"] for t in targets]})["trashed_ids"]
            _unaffected(recordings, done, "moved to the trash")
            return {
                "trashed": [{"id": t["id"], "uuid": t["uuid"], "topic": t["topic"]} for t in targets if t["id"] in done],
                "not_changed": [t["uuid"] for t in targets if t["id"] not in done],
            }

        return await run(_run)

    @mcp.tool(
        name="recover_recordings",
        description=(
            "Restore one or more recordings from the trash back to the recordings list "
            "('Restore' in the Trash tab). recordings are uuids or numeric ids from "
            "list_recordings(view='trash'); ones that are not in the trash are reported under "
            "'not_changed'."
        ),
        structured_output=True,
        annotations=mutating("Recover Trashed Recordings"),
    )
    async def recover_recordings(
        recordings: Annotated[list[str], Field(description="Recording uuids or numeric ids.", min_length=1)],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            targets = _recording_ids(recordings)
            done = client.post("/api/v1/recordings/trash/recover", {"recording_ids": [t["id"] for t in targets]})["recovered_ids"]
            _unaffected(recordings, done, "recovered")
            return {
                "recovered": [{"id": t["id"], "uuid": t["uuid"], "topic": t["topic"]} for t in targets if t["id"] in done],
                "not_changed": [t["uuid"] for t in targets if t["id"] not in done],
            }

        return await run(_run)

    @mcp.tool(
        name="permanently_delete_recordings",
        description=(
            "Permanently delete one or more recordings that are already in the trash ('Delete' in "
            "the Trash tab). Cannot be undone: the recording disappears from every list "
            "(deleted_at is set). Only trashed recordings qualify — use trash_recordings first; "
            "others are reported under 'not_changed'."
        ),
        structured_output=True,
        annotations=mutating("Permanently Delete Trashed Recordings"),
    )
    async def permanently_delete_recordings(
        recordings: Annotated[list[str], Field(description="Trashed recording uuids or numeric ids.", min_length=1)],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            targets = _recording_ids(recordings)
            done = client.delete("/api/v1/recordings/trash/items", {"recording_ids": [t["id"] for t in targets]})["deleted_ids"]
            _unaffected(recordings, done, "permanently deleted (they must be in the trash)")
            return {
                "permanently_deleted": [{"id": t["id"], "uuid": t["uuid"], "topic": t["topic"]} for t in targets if t["id"] in done],
                "not_changed": [t["uuid"] for t in targets if t["id"] not in done],
            }

        return await run(_run)

    @mcp.tool(
        name="empty_recording_trash",
        description=(
            "Permanently delete ALL recordings currently in your trash ('Empty Trash'). Cannot be "
            "undone. Returns the ids that were deleted (an empty list if the trash was empty)."
        ),
        structured_output=True,
        annotations=mutating("Empty Recording Trash"),
    )
    async def empty_recording_trash() -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            done = client.post("/api/v1/recordings/trash/empty")["deleted_ids"]
            return {"permanently_deleted_count": len(done), "permanently_deleted_ids": done}

        return await run(_run)

    @mcp.tool(
        name="dismiss_shared_recordings",
        description=(
            "Remove recordings that other people shared with you from your 'Shared With Me' tab. "
            "Only your access is removed — the owner's recording is untouched. recordings are "
            "uuids or numeric ids from list_recordings(view='shared'). Fails if none of them is "
            "shared with you."
        ),
        structured_output=True,
        annotations=mutating("Dismiss Shared Recordings"),
    )
    async def dismiss_shared_recordings(
        recordings: Annotated[list[str], Field(description="Shared recording uuids or numeric ids.", min_length=1)],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            targets = _recording_ids(recordings)
            done = client.post(
                "/api/v1/recordings/shared/dismiss",
                {"recording_uuids": [t["uuid"] for t in targets]},
            )["dismissed_uuids"]
            _unaffected(
                recordings, done, "dismissed",
                "Only recordings that someone else shared with you can be dismissed — see "
                "list_recordings(view='shared'). To remove a recording you own use trash_recordings.",
            )
            return {
                "dismissed": [{"id": t["id"], "uuid": t["uuid"], "topic": t["topic"]} for t in targets if t["uuid"] in done],
                "not_changed": [t["uuid"] for t in targets if t["uuid"] not in done],
            }

        return await run(_run)

    @mcp.tool(
        name="edit_transcript_segment",
        description=(
            "Edit the text of one transcript segment of a recording you can view (the pencil icon "
            "in the player's transcript panel). segment_index is the 0-based index from "
            "get_recording_transcript. Only the text changes; speaker and timing stay. The edit "
            "is stored as an override on the recording. Saving the segment's original text, or "
            "an empty text, removes the override again."
        ),
        structured_output=True,
        annotations=mutating("Edit Transcript Segment"),
    )
    async def edit_transcript_segment(
        recording: Annotated[str, Field(description="Recording uuid or numeric id.")],
        segment_index: Annotated[int, Field(description="0-based segment index.", ge=0)],
        text: Annotated[str, Field(description="New text of the segment.")],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            info = resolve_recording(recording)
            segment = client.put(
                f"/api/v1/recordings/{info['uuid']}/transcript-segments/{segment_index}",
                {"text": text},
            )
            return {"id": info["id"], "uuid": info["uuid"], "index": segment_index, "speaker": segment.get("speaker"), "text": segment.get("text")}

        return await run(_run)

    @mcp.tool(
        name="list_transcripts",
        description=(
            "List transcripts as the Transcripts tab shows them (trash=false), newest first, or "
            "the trashed ones (trash=true). Rows come from two sources: standalone transcripts "
            "('id' starts with 't:') and transcripts attached to a recording ('id' starts with "
            "'r:', the rest is the recording's uuid). Each row has the name (the meeting topic), "
            "generated_at, file size and 'meeting' — the meeting it belongs to (11-digit "
            "meeting_id; 'linked_by' says whether that is the recording's own link or a match on "
            "topic and time). Read one with get_transcript; pass the 'id' values to the "
            "transcript trash tools."
        ),
        structured_output=True,
        annotations=ro("List Transcripts"),
    )
    async def list_transcripts(
        trash: Annotated[bool, Field(description="List the trashed transcripts instead.")] = False,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            meetings = evidence.my_meetings()
            rows = []
            for t in transcript_rows(trash):
                meeting = None
                if t.get("source") == "recording":
                    try:
                        meeting = evidence.meeting_of_recording(client.get(f"/api/v1/recordings/{t['uuid']}"), meetings)
                    except client.BackendError:
                        meeting = None
                else:
                    match = evidence.meeting_transcribed_at(t.get("name"), parse_stamp(t.get("generated_at")), meetings)
                    meeting = evidence.meeting_ref(match, "topic+time")
                rows.append(
                    {
                        "id": t["id"],
                        "uuid": t.get("uuid"),
                        "source": t["source"],
                        "name": t["name"],
                        "host_name": t.get("host_name"),
                        "host_email": t.get("host_email"),
                        "generated_at": t.get("generated_at"),
                        "file_size_bytes": t.get("file_size_bytes"),
                        "meeting": meeting,
                    }
                )
            return {"trash": trash, "total": len(rows), "transcripts": rows}

        return await run(_run)

    @mcp.tool(
        name="get_transcript",
        description=(
            "Read one transcript from the Transcripts tab — what its Download button gives you. "
            "transcript is an 'id' from list_transcripts ('t:<uuid>' standalone, 'r:<uuid>' "
            "attached to a recording) or a transcript uuid. format='segments' (default) returns "
            "the cues in order, each with index, start and end seconds, speaker and text; "
            "format='vtt' returns the WEBVTT file text itself. A long transcript can be read in "
            "parts with from_seconds / to_seconds (format='segments' only: the cues that start "
            "in that range; 'segment_count' is always the whole transcript's and 'returned' the "
            "number in this answer). This is the transcript file as generated: text corrections "
            "made in a recording's player (edit_transcript_segment) show in "
            "get_recording_transcript, not here. A transcript in the trash cannot be read until "
            "it is recovered."
        ),
        structured_output=True,
        annotations=ro("Get Transcript"),
    )
    async def get_transcript(
        transcript: Annotated[str, Field(description="Transcript id ('t:…' / 'r:…') or uuid.")],
        format: Annotated[TranscriptFormat, Field(description="'segments' (default) or 'vtt'.")] = "segments",
        from_seconds: Annotated[float | None, Field(description="Only segments starting at or after this second.", ge=0)] = None,
        to_seconds: Annotated[float | None, Field(description="Only segments starting before this second.", ge=0)] = None,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            windowed = from_seconds is not None or to_seconds is not None
            if windowed and format == "vtt":
                raise fail(
                    "from_seconds / to_seconds select segments: use them with format='segments'. "
                    "format='vtt' always returns the whole file."
                )
            tid = transcript_ids([transcript])[0]
            source, uuid = tid[0], tid[2:]
            if not re.fullmatch(r"[A-Za-z0-9_\-]+", uuid):
                raise fail(f"transcript id {transcript!r} is not valid. Use an 'id' from list_transcripts.")
            path = f"/api/v1/recordings/transcripts/{uuid}/download" if source == "t" else f"/api/v1/recordings/{uuid}/transcript"
            body, headers = client.get_file(
                path,
                not_found=(
                    f"Transcript {tid} is not available: it does not exist, is in the trash "
                    "(recover_transcripts brings it back) or has no transcript file."
                ),
            )
            text = body.decode("utf-8", errors="replace")
            name_match = re.search(r'filename="([^"]*)"', headers.get("content-disposition", ""))
            cues = evidence.parse_vtt(text)
            out: dict[str, Any] = {
                "id": tid,
                "uuid": uuid,
                "source": "transcript" if source == "t" else "recording",
                "file_name": name_match.group(1) if name_match else f"{uuid}.vtt",
                "size_bytes": len(body),
                "segment_count": len(cues),
                "speakers": sorted({c["speaker"] for c in cues if c["speaker"]}),
            }
            if format == "vtt":
                out["vtt"] = text
            else:
                if from_seconds is not None:
                    cues = [cue for cue in cues if cue["start_seconds"] >= from_seconds]
                if to_seconds is not None:
                    cues = [cue for cue in cues if cue["start_seconds"] < to_seconds]
                out["returned"] = len(cues)
                out["segments"] = cues
            return out

        return await run(_run)

    @mcp.tool(
        name="download_recording_video",
        description=(
            "Download the video file (MP4) of a recording you own or that is shared with you — "
            "what the player streams and its Download button saves. The bytes come back "
            "base64-encoded in 'content_base64'. Files are around 1 MB and the tool returns at "
            "most max_bytes of one per call — 16384 by default, about 22,000 characters of "
            "base64, so that one answer stays small; pass a larger max_bytes (up to 8388608) to "
            "fetch the file in fewer calls. Start at offset 0 and call again with offset = "
            "'next_offset' until it is null, then concatenate the decoded parts. "
            "'total_size_bytes' is the size of the whole file and 'sha256' the hash of the bytes "
            "in this part. recording is its uuid or numeric id. For what was said, "
            "get_recording_transcript is far cheaper."
        ),
        structured_output=True,
        annotations=ro("Download Recording Video"),
    )
    async def download_recording_video(
        recording: Annotated[str, Field(description="Recording uuid or numeric id.")],
        offset: Annotated[int, Field(description="First byte to return (0-based).", ge=0)] = 0,
        max_bytes: Annotated[int, Field(description="Most bytes to return in this call (default 16384).", ge=1, le=_MAX_CHUNK)] = _DEFAULT_CHUNK,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            info = resolve_recording(recording)
            uuid = info["uuid"]
            try:
                body, headers = client.get_file(
                    f"/api/v1/recordings/{uuid}/stream",
                    byte_range=(offset, offset + max_bytes - 1),
                    not_found=f"Recording {uuid} has no video file to download.",
                )
            except client.BackendError as exc:
                if exc.status == 416:
                    raise fail(f"offset {offset} is past the end of recording {uuid}'s video file.") from exc
                raise
            total_match = re.search(r"/(\d+)$", headers.get("content-range", ""))
            total = int(total_match.group(1)) if total_match else offset + len(body)
            end = offset + len(body)
            return {
                "id": info["id"],
                "uuid": uuid,
                "file_name": f"{uuid}.mp4",
                "mime_type": headers.get("content-type", "video/mp4").split(";")[0],
                "total_size_bytes": total,
                "offset": offset,
                "size_bytes": len(body),
                "next_offset": end if end < total else None,
                "sha256": hashlib.sha256(body).hexdigest(),
                "content_base64": base64.b64encode(body).decode("ascii"),
            }

        return await run(_run)

    @mcp.tool(
        name="trash_transcripts",
        description=(
            "Move one or more transcripts you own to the trash ('Delete' in the Transcripts tab); "
            "recoverable with recover_transcripts for 30 days. transcripts are the 'id' values "
            "from list_transcripts ('t:<uuid>' standalone, 'r:<uuid>' recording-attached) or "
            "transcript uuids. Ones already trashed or not yours are reported under "
            "'not_changed'."
        ),
        structured_output=True,
        annotations=mutating("Trash Transcripts"),
    )
    async def trash_transcripts(
        transcripts: Annotated[list[str], Field(description="Transcript ids.", min_length=1)],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            ids = transcript_ids(transcripts)
            done = client.delete("/api/v1/recordings/transcripts", {"ids": ids})["deleted_ids"]
            _unaffected(transcripts, done, "moved to the trash")
            return {"trashed_ids": done, "not_changed": [i for i in ids if i not in done], "transcripts": _transcript_state(ids)}

        return await run(_run)

    @mcp.tool(
        name="recover_transcripts",
        description=(
            "Restore one or more transcripts from the trash back to the Transcripts tab "
            "('Restore'). transcripts are the 'id' values from list_transcripts(trash=true) or "
            "transcript uuids; ones not in the trash are reported under 'not_changed'."
        ),
        structured_output=True,
        annotations=mutating("Recover Trashed Transcripts"),
    )
    async def recover_transcripts(
        transcripts: Annotated[list[str], Field(description="Trashed transcript ids.", min_length=1)],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            ids = transcript_ids(transcripts)
            done = client.post("/api/v1/recordings/transcripts/trash/recover", {"ids": ids})["recovered_ids"]
            _unaffected(transcripts, done, "recovered (they must be in the trash)")
            return {"recovered_ids": done, "not_changed": [i for i in ids if i not in done], "transcripts": _transcript_state(ids)}

        return await run(_run)

    @mcp.tool(
        name="permanently_delete_transcripts",
        description=(
            "Permanently delete one or more transcripts that are already in the trash. Cannot be "
            "undone: a standalone transcript gets deleted_at set; a recording-attached "
            "transcript file is removed. Only trashed transcripts qualify — use trash_transcripts "
            "first; others are reported under 'not_changed'."
        ),
        structured_output=True,
        annotations=mutating("Permanently Delete Trashed Transcripts"),
    )
    async def permanently_delete_transcripts(
        transcripts: Annotated[list[str], Field(description="Trashed transcript ids.", min_length=1)],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            ids = transcript_ids(transcripts)
            done = client.delete("/api/v1/recordings/transcripts/trash/items", {"ids": ids})["deleted_ids"]
            _unaffected(transcripts, done, "permanently deleted (they must be in the trash)")
            return {"permanently_deleted_ids": done, "not_changed": [i for i in ids if i not in done], "transcripts": _transcript_state(ids)}

        return await run(_run)
