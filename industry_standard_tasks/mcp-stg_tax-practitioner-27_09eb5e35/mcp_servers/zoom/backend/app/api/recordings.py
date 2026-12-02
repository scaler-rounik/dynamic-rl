"""HTTP endpoints for the recordings API."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterator
from urllib.parse import quote as urlquote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.config import settings
from app.models.recording import Recording, RecordingChatMessage
from app.schemas.recording import (
    ChatMessage,
    RecordingDeleteResponse,
    RecordingListResponse,
    RecordingPlaybackResponse,
    RecordingRead,
    RecordingRecoverRequest,
    RecordingRecoverResponse,
    RecordingShareDismissRequest,
    RecordingShareDismissResponse,
    RecordingTrashRequest,
    RecordingTrashResponse,
    RecordingUpdateRequest,
    TranscriptDeleteRequest,
    TranscriptDeleteResponse,
    TranscriptListResponse,
    TranscriptRecoverRequest,
    TranscriptRecoverResponse,
    TranscriptSegment,
    TranscriptSegmentUpdateRequest,
)
from app.services import recording_service

router = APIRouter(prefix="/v1/recordings", tags=["recordings"])

# Videos are baked into the Docker image at build time via the root `COPY . .`
# in the Dockerfile. The path resolves to backend/uploads/recordings/<uuid>/video.mp4
# both in local dev and inside the container.
_UPLOADS_ROOT = Path(__file__).resolve().parents[2] / "uploads" / "recordings"
_CHUNK_SIZE = 1024 * 1024  # 1 MB


@router.get("/cloud", response_model=RecordingListResponse)
def list_cloud_recordings(db: Session = Depends(get_db)) -> RecordingListResponse:
    return recording_service.list_recordings(
        db, host_id=settings.current_user_id, storage_type="cloud"
    )


@router.get("/local", response_model=RecordingListResponse)
def list_local_recordings(db: Session = Depends(get_db)) -> RecordingListResponse:
    return recording_service.list_recordings(
        db, host_id=settings.current_user_id, storage_type="local"
    )


@router.get("/shared", response_model=RecordingListResponse)
def list_shared_recordings(db: Session = Depends(get_db)) -> RecordingListResponse:
    return recording_service.list_shared(db, user_id=settings.current_user_id)


@router.post("/shared/dismiss", response_model=RecordingShareDismissResponse)
def dismiss_shared_recordings(
    payload: RecordingShareDismissRequest, db: Session = Depends(get_db)
) -> RecordingShareDismissResponse:
    dismissed = recording_service.dismiss_shared_recordings(
        db,
        user_id=settings.current_user_id,
        recording_uuids=payload.recording_uuids,
    )
    return RecordingShareDismissResponse(dismissed_uuids=dismissed)


@router.get("/transcripts", response_model=TranscriptListResponse)
def list_transcripts(db: Session = Depends(get_db)) -> TranscriptListResponse:
    return recording_service.list_transcripts(db, user_id=settings.current_user_id)


@router.delete("/transcripts", response_model=TranscriptDeleteResponse)
def delete_transcripts(
    payload: TranscriptDeleteRequest, db: Session = Depends(get_db)
) -> TranscriptDeleteResponse:
    """Move transcripts to the trash (recoverable for 30 days)."""
    deleted_ids = recording_service.delete_transcripts(
        db,
        user_id=settings.current_user_id,
        ids=payload.ids,
    )
    return TranscriptDeleteResponse(deleted_ids=deleted_ids)


@router.get("/transcripts/trash", response_model=TranscriptListResponse)
def list_trashed_transcripts(db: Session = Depends(get_db)) -> TranscriptListResponse:
    return recording_service.list_trashed_transcripts(
        db, user_id=settings.current_user_id
    )


@router.post(
    "/transcripts/trash/recover",
    response_model=TranscriptRecoverResponse,
)
def recover_transcripts(
    payload: TranscriptRecoverRequest, db: Session = Depends(get_db)
) -> TranscriptRecoverResponse:
    recovered_ids = recording_service.recover_transcripts(
        db,
        user_id=settings.current_user_id,
        ids=payload.ids,
    )
    return TranscriptRecoverResponse(recovered_ids=recovered_ids)


@router.delete(
    "/transcripts/trash/items",
    response_model=TranscriptDeleteResponse,
)
def permanently_delete_transcripts(
    payload: TranscriptDeleteRequest, db: Session = Depends(get_db)
) -> TranscriptDeleteResponse:
    """Permanently remove trashed transcripts. Cannot be undone."""
    deleted_ids = recording_service.permanently_delete_transcripts(
        db,
        user_id=settings.current_user_id,
        ids=payload.ids,
    )
    return TranscriptDeleteResponse(deleted_ids=deleted_ids)


@router.get("/trash", response_model=RecordingListResponse)
def list_trash(db: Session = Depends(get_db)) -> RecordingListResponse:
    return recording_service.list_trash(db, host_id=settings.current_user_id)


@router.post("/trash", response_model=RecordingTrashResponse)
def trash_recordings(
    payload: RecordingTrashRequest, db: Session = Depends(get_db)
) -> RecordingTrashResponse:
    trashed_ids = recording_service.trash_recordings(
        db,
        host_id=settings.current_user_id,
        recording_ids=payload.recording_ids,
    )
    return RecordingTrashResponse(trashed_ids=trashed_ids)


@router.post("/trash/recover", response_model=RecordingRecoverResponse)
def recover_recordings(
    payload: RecordingRecoverRequest, db: Session = Depends(get_db)
) -> RecordingRecoverResponse:
    recovered_ids = recording_service.recover_recordings(
        db,
        host_id=settings.current_user_id,
        recording_ids=payload.recording_ids,
    )
    return RecordingRecoverResponse(recovered_ids=recovered_ids)


@router.post("/trash/empty", response_model=RecordingDeleteResponse)
def empty_trash(db: Session = Depends(get_db)) -> RecordingDeleteResponse:
    deleted_ids = recording_service.empty_trash(
        db, host_id=settings.current_user_id
    )
    return RecordingDeleteResponse(deleted_ids=deleted_ids)


@router.delete("/trash/items", response_model=RecordingDeleteResponse)
def delete_trashed_recordings(
    payload: RecordingTrashRequest, db: Session = Depends(get_db)
) -> RecordingDeleteResponse:
    deleted_ids = recording_service.delete_recordings_permanently(
        db,
        host_id=settings.current_user_id,
        recording_ids=payload.recording_ids,
    )
    return RecordingDeleteResponse(deleted_ids=deleted_ids)


@router.get("/{uuid}", response_model=RecordingRead)
def get_recording(uuid: str, db: Session = Depends(get_db)) -> RecordingRead:
    rec = recording_service.get_recording_by_uuid(
        db, uuid=uuid, host_id=settings.current_user_id
    )
    if rec is None:
        raise HTTPException(status_code=404, detail="Recording not found")
    return rec


@router.patch("/{uuid}", response_model=RecordingRead)
def update_recording(
    uuid: str,
    payload: RecordingUpdateRequest,
    db: Session = Depends(get_db),
) -> RecordingRead:
    topic = payload.topic.strip() if payload.topic is not None else None
    name = payload.name.strip() if payload.name is not None else None
    if topic is None and name is None:
        raise HTTPException(status_code=400, detail="Provide topic or name")
    if topic is not None and not topic:
        raise HTTPException(status_code=400, detail="Topic must not be empty")
    if name is not None and not name:
        raise HTTPException(status_code=400, detail="Name must not be empty")
    if topic is not None and len(topic) > 255:
        raise HTTPException(status_code=400, detail="Topic too long (max 255)")
    if name is not None and len(name) > 255:
        raise HTTPException(status_code=400, detail="Name too long (max 255)")
    rec = recording_service.update_recording_topic(
        db, uuid=uuid, host_id=settings.current_user_id, topic=topic, name=name
    )
    if rec is None:
        raise HTTPException(status_code=404, detail="Recording not found")
    return rec


def _resolve_video_path(uuid: str) -> Path:
    # Block path traversal: only allow uuids that are simple slugs.
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", uuid):
        raise HTTPException(status_code=400, detail="Invalid recording uuid")
    path = _UPLOADS_ROOT / uuid / "video.mp4"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Recording file not found")
    return path


def _authorize_owner_or_raise(db: Session, uuid: str) -> None:
    """Mirror the ownership check used by get_recording: 404 if the requesting
    user doesn't own a non-deleted recording with this uuid."""
    rec = recording_service.get_recording_by_uuid(
        db, uuid=uuid, host_id=settings.current_user_id
    )
    if rec is None:
        raise HTTPException(status_code=404, detail="Recording not found")


def _iter_file(path: Path, start: int, end: int) -> Iterator[bytes]:
    with path.open("rb") as f:
        f.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            chunk = f.read(min(_CHUNK_SIZE, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


@router.get("/{uuid}/stream")
def stream_recording(
    uuid: str, request: Request, db: Session = Depends(get_db)
) -> StreamingResponse:
    _authorize_owner_or_raise(db, uuid)
    path = _resolve_video_path(uuid)
    file_size = path.stat().st_size
    range_header = request.headers.get("range")

    if range_header is None:
        return StreamingResponse(
            _iter_file(path, 0, file_size - 1),
            media_type="video/mp4",
            headers={
                "Content-Length": str(file_size),
                "Accept-Ranges": "bytes",
            },
        )

    match = re.match(r"bytes=(\d+)-(\d*)", range_header)
    if match is None:
        raise HTTPException(status_code=416, detail="Invalid Range header")
    start = int(match.group(1))
    end = int(match.group(2)) if match.group(2) else file_size - 1
    end = min(end, file_size - 1)
    if start > end:
        raise HTTPException(status_code=416, detail="Range out of bounds")

    return StreamingResponse(
        _iter_file(path, start, end),
        status_code=206,
        media_type="video/mp4",
        headers={
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(end - start + 1),
        },
    )


@router.get("/{uuid}/download")
def download_recording(
    uuid: str, db: Session = Depends(get_db)
) -> StreamingResponse:
    _authorize_owner_or_raise(db, uuid)
    path = _resolve_video_path(uuid)
    file_size = path.stat().st_size
    return StreamingResponse(
        _iter_file(path, 0, file_size - 1),
        media_type="video/mp4",
        headers={
            "Content-Length": str(file_size),
            "Content-Disposition": f'attachment; filename="{uuid}.mp4"',
        },
    )


def _resolve_transcript_path(uuid: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", uuid):
        raise HTTPException(status_code=400, detail="Invalid uuid")
    path = _UPLOADS_ROOT / uuid / "transcript.vtt"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Transcript not found")
    return path


def _safe_filename_token(value: str) -> str:
    """Sanitize a user-supplied string for use in a Content-Disposition
    `filename` quoted-string. Strips control characters (which would let an
    attacker break out of the header) and characters that aren't legal in
    quoted-strings, then trims to a sensible length."""
    # Drop CR/LF and other C0/C1 controls — these terminate header lines.
    cleaned = re.sub(r"[\x00-\x1f\x7f]", "", value)
    # Quoted-string can contain almost anything except `"` and `\`. Replace
    # them with a hyphen rather than trying to escape, since browsers vary
    # in how they handle backslashes here.
    cleaned = cleaned.replace('"', "-").replace("\\", "-")
    cleaned = cleaned.strip()
    return cleaned[:120] or "transcript"


def _stream_transcript_for(
    db: Session, source: str, uuid: str
) -> StreamingResponse:
    """Shared download flow for both recording-attached and standalone
    transcripts. Authorizes the request via the service helper, then streams
    the VTT file with a friendly Content-Disposition filename."""
    user_id = settings.current_user_id
    resolved = recording_service.get_transcript_file_path_segment(
        db, user_id=user_id, source=source, uuid=uuid
    )
    if resolved is None:
        raise HTTPException(status_code=404, detail="Transcript not found")
    path = _resolve_transcript_path(resolved)
    file_size = path.stat().st_size
    topic = recording_service.get_transcript_topic(
        db, user_id=user_id, source=source, uuid=uuid
    )
    # Sanitize before interpolating into the header — the topic flows from
    # user-supplied data and the uuid is the safe fallback.
    base_name = _safe_filename_token(topic) if topic else uuid
    # Match the file body (text/vtt) with a `.vtt` extension so the saved
    # file opens in a transcript viewer rather than a generic text editor.
    safe_filename = f"{base_name}'s transcript.vtt"
    # Browsers also accept `filename*` (RFC 6266) which percent-encodes the
    # value and survives non-ASCII/edge characters cleanly.
    encoded_filename = urlquote(safe_filename, safe="")
    return StreamingResponse(
        _iter_file(path, 0, file_size - 1),
        media_type="text/vtt",
        headers={
            "Content-Length": str(file_size),
            "Content-Disposition": (
                f'attachment; filename="{safe_filename}"; '
                f"filename*=UTF-8''{encoded_filename}"
            ),
        },
    )


_VTT_TIME = re.compile(
    r"(\d+):(\d{2}):(\d{2})\.(\d{3})\s*-->\s*(\d+):(\d{2}):(\d{2})\.(\d{3})"
)

# Mirrors the seed palette in `users.avatar_initials_color` so a recurring
# speaker name lands on a consistent, on-brand color across recordings.
_SPEAKER_COLORS = (
    "#3a8d6b",
    "#007c7c",
    "#b36200",
    "#1a73e8",
    "#c41d4d",
    "#5e4fa2",
    "#2d8a3e",
    "#d97706",
    "#6d28d9",
    "#0891b2",
    "#be185d",
    "#e0511c",
)


def _vtt_seconds(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def _speaker_initials(name: str) -> str:
    """Take initials from word-tokens, ignoring pure-digit tokens (e.g.
    `Ajay yadav 123` → `AY`, not `A1`). Falls back to the first letter when
    the cleaned list collapses to a single token."""
    parts = [p for p in re.split(r"\s+", name.strip()) if p and not p.isdigit()]
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0][:1].upper()
    return (parts[0][:1] + parts[-1][:1]).upper()


def _speaker_color(name: str) -> str:
    h = 0
    for ch in name:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return _SPEAKER_COLORS[h % len(_SPEAKER_COLORS)]


def _parse_vtt_segments(path: Path) -> list[TranscriptSegment]:
    """Minimal WEBVTT parser tailored to the seeded transcripts: cue lines
    look like `HH:MM:SS.mmm --> HH:MM:SS.mmm` with one or more text lines
    underneath, optionally prefixed by `Speaker Name: `. We only handle what
    the seed produces — no styling, regions, or NOTE blocks."""
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    segments: list[TranscriptSegment] = []
    i = 0
    while i < len(lines):
        match = _VTT_TIME.match(lines[i].strip())
        if not match:
            i += 1
            continue
        start = _vtt_seconds(match.group(1), match.group(2), match.group(3), match.group(4))
        end = _vtt_seconds(match.group(5), match.group(6), match.group(7), match.group(8))
        i += 1
        body_parts: list[str] = []
        while i < len(lines) and lines[i].strip():
            body_parts.append(lines[i].strip())
            i += 1
        body = " ".join(body_parts).strip()
        speaker: str | None = None
        if ": " in body:
            head, _, tail = body.partition(": ")
            # Treat `Name: text` as speaker-prefixed when the head is a
            # reasonably-short single line. Names may contain digits (e.g.
            # `Ajay yadav 123`), so we only filter on length and absence of
            # mid-name punctuation that would suggest a non-name prefix.
            if head and len(head) <= 60 and "\n" not in head:
                speaker = head.strip()
                body = tail
        segments.append(
            TranscriptSegment(
                start_seconds=start,
                end_seconds=end,
                speaker=speaker,
                speaker_initials=_speaker_initials(speaker) if speaker else None,
                speaker_color=_speaker_color(speaker) if speaker else None,
                text=body,
            )
        )
    return segments


def _load_chat_messages(db: Session, uuid: str) -> list[ChatMessage]:
    """Read the chat log for a recording from the `recording_chat_messages`
    table. Empty list when the recording has no captured chat — playback
    view shows a blank chat tab in that case."""
    rows = db.execute(
        select(RecordingChatMessage)
        .join(Recording, Recording.id == RecordingChatMessage.recording_id)
        .where(Recording.uuid == uuid)
        .order_by(
            RecordingChatMessage.sent_at_seconds.asc(),
            RecordingChatMessage.id.asc(),
        )
    ).scalars()
    return [
        ChatMessage(
            sender_name=row.sender_name,
            sender_initials=row.sender_initials,
            sender_color=row.sender_color,
            timestamp=row.timestamp_label,
            text=row.body,
        )
        for row in rows
    ]


def _load_overrides(rec: Recording) -> dict[int, str]:
    """Parse the recording's transcript_overrides JSON blob into an
    {index: edited_body} map. Tolerates malformed values by returning
    an empty dict — the playback page should never 500 because someone
    hand-edited a row."""
    raw = rec.transcript_overrides
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    if not isinstance(parsed, dict):
        return {}
    out: dict[int, str] = {}
    for k, v in parsed.items():
        try:
            idx = int(k)
        except (TypeError, ValueError):
            continue
        if isinstance(v, str):
            out[idx] = v
    return out


def _apply_overrides(
    segments: list[TranscriptSegment], overrides: dict[int, str]
) -> list[TranscriptSegment]:
    """Replace `text` on segments whose index is in `overrides`. Speaker /
    timing fields stay derived from the VTT — only the body is editable
    from the playback panel today."""
    if not overrides:
        return segments
    out: list[TranscriptSegment] = []
    for idx, seg in enumerate(segments):
        if idx in overrides:
            out.append(seg.model_copy(update={"text": overrides[idx]}))
        else:
            out.append(seg)
    return out


@router.get("/{uuid}/playback", response_model=RecordingPlaybackResponse)
def get_recording_playback(
    uuid: str, db: Session = Depends(get_db)
) -> RecordingPlaybackResponse:
    """Side-panel data for the dedicated playback page: parsed transcript
    cues + meeting chat log. Authorization mirrors the detail endpoint."""
    _authorize_owner_or_raise(db, uuid)
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", uuid):
        raise HTTPException(status_code=400, detail="Invalid recording uuid")

    segments: list[TranscriptSegment] = []
    transcript_path = _UPLOADS_ROOT / uuid / "transcript.vtt"
    if transcript_path.is_file():
        segments = _parse_vtt_segments(transcript_path)

    rec = db.execute(
        select(Recording).where(Recording.uuid == uuid)
    ).scalar_one_or_none()
    if rec is not None:
        segments = _apply_overrides(segments, _load_overrides(rec))

    return RecordingPlaybackResponse(
        transcript_segments=segments,
        chat_messages=_load_chat_messages(db, uuid),
    )


@router.put(
    "/{uuid}/transcript-segments/{index}",
    response_model=TranscriptSegment,
)
def update_transcript_segment(
    uuid: str,
    index: int,
    payload: TranscriptSegmentUpdateRequest,
    db: Session = Depends(get_db),
) -> TranscriptSegment:
    """Persist an edited body for a single transcript segment. Only the
    text changes — speaker and timing remain bound to the VTT cue. The
    new value lives in `recordings.transcript_overrides` keyed by index,
    so the on-disk transcript stays as-is and we can revert by clearing
    the override."""
    _authorize_owner_or_raise(db, uuid)
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", uuid):
        raise HTTPException(status_code=400, detail="Invalid recording uuid")
    if index < 0:
        raise HTTPException(status_code=400, detail="Invalid segment index")

    transcript_path = _UPLOADS_ROOT / uuid / "transcript.vtt"
    if not transcript_path.is_file():
        raise HTTPException(status_code=404, detail="Transcript not found")
    segments = _parse_vtt_segments(transcript_path)
    if index >= len(segments):
        raise HTTPException(status_code=404, detail="Segment index out of range")

    rec = db.execute(
        select(Recording).where(Recording.uuid == uuid)
    ).scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=404, detail="Recording not found")

    overrides = _load_overrides(rec)
    new_text = payload.text.strip()
    base_text = segments[index].text.strip()
    if new_text == base_text or new_text == "":
        # Reverting to the VTT original (or clearing the field) drops the
        # override row so we don't accumulate dead entries.
        overrides.pop(index, None)
    else:
        overrides[index] = payload.text
    rec.transcript_overrides = (
        json.dumps({str(k): v for k, v in overrides.items()})
        if overrides
        else None
    )
    db.commit()

    return segments[index].model_copy(
        update={"text": overrides.get(index, segments[index].text)}
    )


@router.get("/{uuid}/transcript")
def download_recording_transcript(
    uuid: str, db: Session = Depends(get_db)
) -> StreamingResponse:
    """Recording-attached transcripts (rec-001, rec-002, ...). Standalone
    transcripts use `/transcripts/{uuid}/download` instead so the URL space
    matches the data model after the transcripts split."""
    return _stream_transcript_for(db, source="r", uuid=uuid)


@router.get("/transcripts/{uuid}/download")
def download_standalone_transcript(
    uuid: str, db: Session = Depends(get_db)
) -> StreamingResponse:
    return _stream_transcript_for(db, source="t", uuid=uuid)
