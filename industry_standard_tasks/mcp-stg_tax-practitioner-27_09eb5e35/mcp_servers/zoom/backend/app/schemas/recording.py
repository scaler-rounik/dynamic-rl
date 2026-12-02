"""Pydantic schemas for the recordings API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class RecordingFileRead(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: int
    file_type: str
    file_extension: str | None
    file_size_bytes: int | None
    download_url: str | None
    play_url: str | None
    recording_type: str | None
    status: str


class RecordingRead(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: int
    uuid: str
    topic: str
    name: str
    storage_type: str
    start_time: datetime | None
    duration_seconds: int | None
    total_size_bytes: int | None
    share_url: str | None
    password: str | None
    has_transcript: bool
    in_trash: bool
    trashed_at: datetime | None
    host_name: str
    host_avatar: str | None
    # 11-digit meeting id from the linked Meeting row, formatted as
    # `NNN NNNN NNNN`. Null when the recording isn't tied to a meeting,
    # in which case the frontend falls back to a uuid-derived placeholder.
    meeting_id_display: str | None
    recording_files: list[RecordingFileRead]


class RecordingUpdateRequest(BaseModel):
    topic: str | None = None
    name: str | None = None


class RecordingListResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    recordings: list[RecordingRead]
    total: int


class RecordingTrashRequest(BaseModel):
    recording_ids: list[int]


class RecordingTrashResponse(BaseModel):
    trashed_ids: list[int]


class RecordingRecoverRequest(BaseModel):
    recording_ids: list[int]


class RecordingRecoverResponse(BaseModel):
    recovered_ids: list[int]


class RecordingDeleteResponse(BaseModel):
    deleted_ids: list[int]


class RecordingShareDismissRequest(BaseModel):
    """Request body for the recipient-side dismiss endpoint. The recipient
    isn't deleting the source recording — they're removing their own access
    by dropping the corresponding `recording_shares` row."""

    recording_uuids: list[str]


class RecordingShareDismissResponse(BaseModel):
    dismissed_uuids: list[str]


class TranscriptSegment(BaseModel):
    """One cue from a recording's WEBVTT transcript. The avatar fields are
    derived (initials + a stable color hashed from the speaker name) so the
    transcript panel can render the same avatar treatment Zoom uses without
    requiring every speaker to have a backing user record."""

    model_config = ConfigDict(populate_by_name=True)

    start_seconds: float
    end_seconds: float
    speaker: str | None
    speaker_initials: str | None
    speaker_color: str | None
    text: str


class ChatMessage(BaseModel):
    """One in-meeting chat message tied to a recording."""

    model_config = ConfigDict(populate_by_name=True)

    sender_name: str
    sender_initials: str
    sender_color: str
    timestamp: str
    text: str


class TranscriptSegmentUpdateRequest(BaseModel):
    """PUT body for editing a single transcript segment from the playback
    panel. The server identifies the segment by its index in the parsed
    VTT (0-based) — that's stable as long as the underlying file isn't
    re-ordered, which we control."""

    text: str


class RecordingPlaybackResponse(BaseModel):
    """Side panel data for the recording playback view: parsed transcript
    cues plus the meeting chat log. Both fields are always present so the
    frontend can render the empty state without branching on missing keys."""

    model_config = ConfigDict(populate_by_name=True)

    transcript_segments: list[TranscriptSegment]
    chat_messages: list[ChatMessage]


class TranscriptRead(BaseModel):
    """Flat shape for the Transcripts tab — unifies standalone transcripts
    and transcripts attached to a video recording.

    `id` is a source-prefixed identifier (`t:<uuid>` for standalone,
    `r:<uuid>` for a recording-attached transcript). The frontend treats
    it as opaque and passes it back unchanged on delete.
    """

    model_config = ConfigDict(populate_by_name=True)

    id: str
    uuid: str
    source: Literal["transcript", "recording"]
    name: str
    meeting_id_display: str
    host_name: str
    host_email: str | None
    generated_at: datetime | None
    download_url: str | None
    file_size_bytes: int | None


class TranscriptListResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    transcripts: list[TranscriptRead]
    total: int


class TranscriptDeleteRequest(BaseModel):
    ids: list[str]


class TranscriptDeleteResponse(BaseModel):
    """Returned by both the trash (soft) and permanent delete endpoints —
    callers care which ids the server accepted, not the trashed/deleted
    distinction (the route they called already encodes that)."""

    deleted_ids: list[str]


class TranscriptRecoverRequest(BaseModel):
    ids: list[str]


class TranscriptRecoverResponse(BaseModel):
    recovered_ids: list[str]
