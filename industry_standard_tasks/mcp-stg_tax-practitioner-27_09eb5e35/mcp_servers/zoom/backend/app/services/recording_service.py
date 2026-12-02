"""Persistence layer for the recordings API."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.models.meeting import Meeting
from app.models.recording import Recording, RecordingFile, RecordingShare
from app.models.transcript import Transcript, TranscriptShare
from app.models.user import User
from app.schemas.recording import (
    RecordingFileRead,
    RecordingListResponse,
    RecordingRead,
    TranscriptListResponse,
    TranscriptRead,
)


def _share_active(now: datetime, share_cls: Any) -> "ColumnElement[bool]":
    """SQL fragment that's truthy only for share rows still in their valid
    window: either no expiry was set, or the expiry is in the future. Applied
    everywhere we accept a share as proof of access so an expired row stops
    granting visibility/permission.

    `share_cls` is typed as Any because both `RecordingShare` and
    `TranscriptShare` carry an `expires_at` column but don't share a base
    class — duck-typing on the column attribute is the simplest way to keep
    one helper for both.
    """
    return or_(share_cls.expires_at.is_(None), share_cls.expires_at > now)


def _formatted_meeting_id(uuid: str) -> str:
    """Match the frontend's `formatMeetingId` so the Transcripts tab shows the
    same numeric ID a user sees on the recording cards.

    Both sides use a 32-bit FNV-style hash of the uuid, then take the first
    11 digits and group them as `NNN NNNN NNNN`. Keeping the algorithm in
    sync (not just the rendering) means support tickets that reference the
    visible ID resolve to the right recording.
    """
    h = 0
    for ch in uuid:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    digits = str(h).rjust(11, "0")[:11]
    return f"{digits[0:3]} {digits[3:7]} {digits[7:11]}"


def _files_by_recording_id(
    db: Session, recording_ids: list[int]
) -> dict[int, list[RecordingFile]]:
    """Batch-load all files for the given recording IDs in a single query."""
    if not recording_ids:
        return {}
    rows = db.execute(
        select(RecordingFile).where(RecordingFile.recording_id.in_(recording_ids))
    ).scalars()
    grouped: dict[int, list[RecordingFile]] = defaultdict(list)
    for f in rows:
        grouped[f.recording_id].append(f)
    return grouped


def _file_to_read(f: RecordingFile) -> RecordingFileRead:
    return RecordingFileRead(
        id=f.id,
        file_type=f.file_type,
        file_extension=f.file_extension,
        file_size_bytes=f.file_size_bytes,
        download_url=f.download_url,
        play_url=f.play_url,
        recording_type=f.recording_type,
        status=f.status,
    )


def _format_meeting_id_string(meeting_id: str) -> str:
    """Render a stored 11-digit meeting id (e.g. `72767171212`) into the
    canonical `NNN NNNN NNNN` display grouping. Pads short ids on the left
    so values like `1234567` still render with a stable shape."""
    digits = "".join(ch for ch in meeting_id if ch.isdigit()).rjust(11, "0")[:11]
    return f"{digits[0:3]} {digits[3:7]} {digits[7:11]}"


def _to_read(
    recording: Recording,
    files: list[RecordingFile],
    host: User | None,
    meeting_id_display: str | None = None,
) -> RecordingRead:
    return RecordingRead(
        id=recording.id,
        uuid=recording.uuid,
        topic=recording.topic,
        name=recording.name,
        storage_type=recording.storage_type,
        start_time=recording.start_time,
        duration_seconds=recording.duration_seconds,
        total_size_bytes=recording.total_size_bytes,
        share_url=recording.share_url,
        password=recording.password,
        has_transcript=bool(recording.has_transcript),
        in_trash=bool(recording.in_trash),
        trashed_at=recording.trashed_at,
        host_name=host.display_name if host else "Unknown",
        host_avatar=host.avatar_url if host else None,
        meeting_id_display=meeting_id_display,
        recording_files=[_file_to_read(f) for f in files],
    )


def list_recordings(
    db: Session,
    host_id: int,
    storage_type: str,
    in_trash: bool = False,
) -> RecordingListResponse:
    rows = list(
        db.execute(
            select(Recording).where(
                Recording.host_id == host_id,
                Recording.storage_type == storage_type,
                Recording.in_trash == (1 if in_trash else 0),
                Recording.deleted_at.is_(None),
            )
            .order_by(Recording.start_time.desc())
        ).scalars()
    )

    host = db.execute(select(User).where(User.id == host_id)).scalar_one_or_none()
    files_map = _files_by_recording_id(db, [rec.id for rec in rows])

    results = [_to_read(rec, files_map.get(rec.id, []), host) for rec in rows]
    return RecordingListResponse(recordings=results, total=len(results))


def list_transcripts(db: Session, user_id: int) -> TranscriptListResponse:
    """Transcripts visible to the user, unified across two sources:

    1. Standalone transcripts (transcripts table) the user owns or that are
       shared with them via transcript_shares.
    2. Recording-attached vtt files for video recordings the user owns or
       that are shared with them via recording_shares.

    Each result carries a source-prefixed `id` so the frontend can identify
    rows without worrying about ID collisions between the two tables.
    """

    now = datetime.utcnow()

    # Source 1 — standalone transcripts. Shares only count when still active.
    standalone_rows = list(
        db.execute(
            select(Transcript)
            .outerjoin(
                TranscriptShare,
                (TranscriptShare.transcript_id == Transcript.id)
                & (TranscriptShare.shared_with_user_id == user_id)
                & _share_active(now, TranscriptShare),
            )
            .where(
                Transcript.in_trash == 0,
                Transcript.deleted_at.is_(None),
                (Transcript.host_id == user_id)
                | (TranscriptShare.shared_with_user_id == user_id),
            )
            .order_by(Transcript.generated_at.desc())
        ).scalars()
    )

    # Source 2 — recordings that have a vtt file attached.
    recording_rows = list(
        db.execute(
            select(Recording, RecordingFile)
            .join(RecordingFile, RecordingFile.recording_id == Recording.id)
            .outerjoin(
                RecordingShare,
                (RecordingShare.recording_id == Recording.id)
                & (RecordingShare.shared_with_user_id == user_id)
                & _share_active(now, RecordingShare),
            )
            .where(
                Recording.has_transcript == 1,
                Recording.in_trash == 0,
                Recording.deleted_at.is_(None),
                RecordingFile.file_type == "vtt",
                RecordingFile.in_trash == 0,
                (Recording.host_id == user_id)
                | (RecordingShare.shared_with_user_id == user_id),
            )
            .order_by(RecordingFile.created_at.desc())
        ).all()
    )

    host_ids: set[int] = set()
    for t in standalone_rows:
        host_ids.add(t.host_id)
    for rec, _ in recording_rows:
        host_ids.add(rec.host_id)

    hosts = (
        db.execute(select(User).where(User.id.in_(host_ids))).scalars()
        if host_ids
        else []
    )
    host_map = {h.id: h for h in hosts}

    results: list[TranscriptRead] = []
    for t in standalone_rows:
        host = host_map.get(t.host_id)
        results.append(
            TranscriptRead(
                id=f"t:{t.uuid}",
                uuid=t.uuid,
                source="transcript",
                name=t.topic,
                meeting_id_display=_formatted_meeting_id(t.uuid),
                host_name=host.display_name if host else "Unknown",
                host_email=host.email if host else None,
                generated_at=t.generated_at or t.created_at,
                download_url=t.download_url,
                file_size_bytes=t.file_size_bytes,
            )
        )
    for rec, f in recording_rows:
        host = host_map.get(rec.host_id)
        results.append(
            TranscriptRead(
                id=f"r:{rec.uuid}",
                uuid=rec.uuid,
                source="recording",
                name=rec.topic,
                meeting_id_display=_formatted_meeting_id(rec.uuid),
                host_name=host.display_name if host else "Unknown",
                host_email=host.email if host else None,
                generated_at=f.created_at,
                download_url=f.download_url,
                file_size_bytes=f.file_size_bytes,
            )
        )

    # Final ordering: newest generated_at first, regardless of source.
    results.sort(
        key=lambda r: r.generated_at or datetime.min,
        reverse=True,
    )
    return TranscriptListResponse(transcripts=results, total=len(results))


def _split_transcript_ids(ids: list[str]) -> tuple[list[str], list[str]]:
    """Split source-prefixed ids (e.g. `t:<uuid>` / `r:<uuid>`) into the two
    pools the trash flow operates on."""
    transcript_uuids: list[str] = []
    recording_uuids: list[str] = []
    for raw in ids:
        if raw.startswith("t:"):
            transcript_uuids.append(raw[2:])
        elif raw.startswith("r:"):
            recording_uuids.append(raw[2:])
    return transcript_uuids, recording_uuids


def delete_transcripts(
    db: Session, user_id: int, ids: list[str]
) -> list[str]:
    """Move transcripts the user owns into the trash (recoverable for 30 days).

    Standalone transcripts get `in_trash` flagged + `trashed_at` stamped. The
    recording-attached vtt rows do the same on `recording_files` and clear
    `Recording.has_transcript` so the active list hides them. Recipients of
    shared transcripts can't trash the source — only the owner can.

    `ids` is the source-prefixed identifier list returned by `list_transcripts`
    (e.g. `t:<uuid>` for standalone, `r:<uuid>` for recording-attached).
    """
    if not ids:
        return []

    transcript_uuids, recording_uuids = _split_transcript_ids(ids)
    trashed: list[str] = []
    now = datetime.utcnow()

    if transcript_uuids:
        rows = list(
            db.execute(
                select(Transcript.uuid).where(
                    Transcript.uuid.in_(transcript_uuids),
                    Transcript.host_id == user_id,
                    Transcript.in_trash == 0,
                    Transcript.deleted_at.is_(None),
                )
            ).scalars()
        )
        if rows:
            db.execute(
                update(Transcript)
                .where(Transcript.uuid.in_(rows))
                .values(in_trash=1, trashed_at=now, updated_at=now)
            )
            trashed.extend(f"t:{u}" for u in rows)

    if recording_uuids:
        rec_ids = list(
            db.execute(
                select(Recording.id, Recording.uuid).where(
                    Recording.uuid.in_(recording_uuids),
                    Recording.host_id == user_id,
                    Recording.has_transcript == 1,
                    Recording.in_trash == 0,
                    Recording.deleted_at.is_(None),
                )
            ).all()
        )
        if rec_ids:
            ids_only = [r.id for r in rec_ids]
            db.execute(
                update(Recording)
                .where(Recording.id.in_(ids_only))
                .values(has_transcript=0, updated_at=now)
            )
            db.execute(
                update(RecordingFile)
                .where(
                    (RecordingFile.recording_id.in_(ids_only))
                    & (RecordingFile.file_type == "vtt")
                    & (RecordingFile.in_trash == 0)
                )
                .values(in_trash=1, trashed_at=now)
            )
            trashed.extend(f"r:{r.uuid}" for r in rec_ids)

    if trashed:
        db.commit()
    return trashed


def list_trashed_transcripts(
    db: Session, user_id: int
) -> TranscriptListResponse:
    """Trashed transcripts visible to the user (owners only — shares don't
    grant trash visibility). Same response shape as `list_transcripts` so the
    frontend can reuse the row type."""

    standalone_rows = list(
        db.execute(
            select(Transcript)
            .where(
                Transcript.host_id == user_id,
                Transcript.in_trash == 1,
                Transcript.deleted_at.is_(None),
            )
            .order_by(Transcript.trashed_at.desc())
        ).scalars()
    )

    recording_rows = list(
        db.execute(
            select(Recording, RecordingFile)
            .join(RecordingFile, RecordingFile.recording_id == Recording.id)
            .where(
                Recording.host_id == user_id,
                Recording.in_trash == 0,
                Recording.deleted_at.is_(None),
                RecordingFile.file_type == "vtt",
                RecordingFile.in_trash == 1,
            )
            .order_by(RecordingFile.trashed_at.desc())
        ).all()
    )

    host_ids: set[int] = set()
    for t in standalone_rows:
        host_ids.add(t.host_id)
    for rec, _ in recording_rows:
        host_ids.add(rec.host_id)
    hosts = (
        db.execute(select(User).where(User.id.in_(host_ids))).scalars()
        if host_ids
        else []
    )
    host_map = {h.id: h for h in hosts}

    results: list[TranscriptRead] = []
    for t in standalone_rows:
        host = host_map.get(t.host_id)
        results.append(
            TranscriptRead(
                id=f"t:{t.uuid}",
                uuid=t.uuid,
                source="transcript",
                name=t.topic,
                meeting_id_display=_formatted_meeting_id(t.uuid),
                host_name=host.display_name if host else "Unknown",
                host_email=host.email if host else None,
                generated_at=t.generated_at or t.created_at,
                download_url=None,
                file_size_bytes=t.file_size_bytes,
            )
        )
    for rec, vtt in recording_rows:
        host = host_map.get(rec.host_id)
        results.append(
            TranscriptRead(
                id=f"r:{rec.uuid}",
                uuid=rec.uuid,
                source="recording",
                name=rec.topic,
                meeting_id_display=_formatted_meeting_id(rec.uuid),
                host_name=host.display_name if host else "Unknown",
                host_email=host.email if host else None,
                generated_at=vtt.created_at,
                download_url=None,
                file_size_bytes=vtt.file_size_bytes,
            )
        )
    return TranscriptListResponse(transcripts=results, total=len(results))


def recover_transcripts(
    db: Session, user_id: int, ids: list[str]
) -> list[str]:
    """Move trashed transcripts back to the active list."""
    if not ids:
        return []
    transcript_uuids, recording_uuids = _split_transcript_ids(ids)
    recovered: list[str] = []
    now = datetime.utcnow()

    if transcript_uuids:
        rows = list(
            db.execute(
                select(Transcript.uuid).where(
                    Transcript.uuid.in_(transcript_uuids),
                    Transcript.host_id == user_id,
                    Transcript.in_trash == 1,
                    Transcript.deleted_at.is_(None),
                )
            ).scalars()
        )
        if rows:
            db.execute(
                update(Transcript)
                .where(Transcript.uuid.in_(rows))
                .values(in_trash=0, trashed_at=None, updated_at=now)
            )
            recovered.extend(f"t:{u}" for u in rows)

    if recording_uuids:
        rec_ids = list(
            db.execute(
                select(Recording.id, Recording.uuid).where(
                    Recording.uuid.in_(recording_uuids),
                    Recording.host_id == user_id,
                    Recording.in_trash == 0,
                    Recording.deleted_at.is_(None),
                )
            ).all()
        )
        if rec_ids:
            ids_only = [r.id for r in rec_ids]
            updated = db.execute(
                update(RecordingFile)
                .where(
                    (RecordingFile.recording_id.in_(ids_only))
                    & (RecordingFile.file_type == "vtt")
                    & (RecordingFile.in_trash == 1)
                )
                .values(in_trash=0, trashed_at=None)
            )
            if updated.rowcount:
                # Restoring a vtt also re-flags the parent recording so the
                # active transcripts list shows it again.
                db.execute(
                    update(Recording)
                    .where(Recording.id.in_(ids_only))
                    .values(has_transcript=1, updated_at=now)
                )
                recovered.extend(f"r:{r.uuid}" for r in rec_ids)

    if recovered:
        db.commit()
    return recovered


def permanently_delete_transcripts(
    db: Session, user_id: int, ids: list[str]
) -> list[str]:
    """Permanently remove trashed transcripts. Standalone rows get
    `deleted_at` stamped; recording-attached vtt rows are physically removed."""
    if not ids:
        return []
    transcript_uuids, recording_uuids = _split_transcript_ids(ids)
    deleted: list[str] = []
    now = datetime.utcnow()

    if transcript_uuids:
        rows = list(
            db.execute(
                select(Transcript.uuid).where(
                    Transcript.uuid.in_(transcript_uuids),
                    Transcript.host_id == user_id,
                    Transcript.in_trash == 1,
                    Transcript.deleted_at.is_(None),
                )
            ).scalars()
        )
        if rows:
            db.execute(
                update(Transcript)
                .where(Transcript.uuid.in_(rows))
                .values(deleted_at=now, updated_at=now)
            )
            deleted.extend(f"t:{u}" for u in rows)

    if recording_uuids:
        rec_ids = list(
            db.execute(
                select(Recording.id, Recording.uuid).where(
                    Recording.uuid.in_(recording_uuids),
                    Recording.host_id == user_id,
                )
            ).all()
        )
        if rec_ids:
            ids_only = [r.id for r in rec_ids]
            result = db.execute(
                RecordingFile.__table__.delete().where(
                    (RecordingFile.recording_id.in_(ids_only))
                    & (RecordingFile.file_type == "vtt")
                    & (RecordingFile.in_trash == 1)
                )
            )
            if result.rowcount:
                deleted.extend(f"r:{r.uuid}" for r in rec_ids)

    if deleted:
        db.commit()
    return deleted


def get_transcript_file_path_segment(
    db: Session, user_id: int, source: str, uuid: str
) -> str | None:
    """Resolve which on-disk directory holds the transcript file for the
    given source+uuid, after authorizing the user can access it.

    Returns the directory name under `uploads/recordings/` (we keep all
    transcripts in that tree even after the schema split), or None when
    the user lacks access or the row is missing/deleted.
    """
    now = datetime.utcnow()
    if source == "t":
        owner_or_share = db.execute(
            select(Transcript.uuid)
            .outerjoin(
                TranscriptShare,
                (TranscriptShare.transcript_id == Transcript.id)
                & (TranscriptShare.shared_with_user_id == user_id)
                & _share_active(now, TranscriptShare),
            )
            .where(
                Transcript.uuid == uuid,
                Transcript.in_trash == 0,
                Transcript.deleted_at.is_(None),
                (Transcript.host_id == user_id)
                | (TranscriptShare.shared_with_user_id == user_id),
            )
        ).scalar_one_or_none()
        return owner_or_share
    if source == "r":
        owner_or_share = db.execute(
            select(Recording.uuid)
            .outerjoin(
                RecordingShare,
                (RecordingShare.recording_id == Recording.id)
                & (RecordingShare.shared_with_user_id == user_id)
                & _share_active(now, RecordingShare),
            )
            .where(
                Recording.uuid == uuid,
                Recording.has_transcript == 1,
                Recording.in_trash == 0,
                Recording.deleted_at.is_(None),
                (Recording.host_id == user_id)
                | (RecordingShare.shared_with_user_id == user_id),
            )
        ).scalar_one_or_none()
        return owner_or_share
    return None


def get_transcript_topic(
    db: Session, user_id: int, source: str, uuid: str
) -> str | None:
    """Look up the human-readable name for the Content-Disposition filename."""
    if source == "t":
        return db.execute(
            select(Transcript.topic).where(
                Transcript.uuid == uuid,
                Transcript.in_trash == 0,
                Transcript.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
    if source == "r":
        return db.execute(
            select(Recording.topic).where(
                Recording.uuid == uuid,
                Recording.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
    return None


def list_shared(db: Session, user_id: int) -> RecordingListResponse:
    """Recordings shared with the given user (the user is a recipient on a
    `recording_shares` row, not the owner). Each row resolves its own host
    so the UI can show the original owner's name and avatar."""
    now = datetime.utcnow()
    rows = list(
        db.execute(
            select(Recording)
            .join(RecordingShare, RecordingShare.recording_id == Recording.id)
            .where(
                RecordingShare.shared_with_user_id == user_id,
                _share_active(now, RecordingShare),
                Recording.host_id != user_id,
                Recording.in_trash == 0,
                Recording.deleted_at.is_(None),
            )
            .order_by(Recording.start_time.desc())
        ).scalars()
    )

    host_ids = {rec.host_id for rec in rows}
    hosts = (
        db.execute(select(User).where(User.id.in_(host_ids))).scalars()
        if host_ids
        else []
    )
    host_map = {h.id: h for h in hosts}
    files_map = _files_by_recording_id(db, [rec.id for rec in rows])

    results = [
        _to_read(rec, files_map.get(rec.id, []), host_map.get(rec.host_id))
        for rec in rows
    ]
    return RecordingListResponse(recordings=results, total=len(results))


def dismiss_shared_recordings(
    db: Session, user_id: int, recording_uuids: list[str]
) -> list[str]:
    """Recipient-side dismissal: remove the user's own `recording_shares`
    rows for the given recording uuids. The source recordings stay intact —
    only this user's access is revoked, so the items disappear from their
    Shared with me tab."""
    if not recording_uuids:
        return []

    # Resolve uuids → ids the user actually has a share row for. Anything
    # the user doesn't have a share for (or owns themselves) is silently
    # skipped to keep the response idempotent.
    #
    # We deliberately do NOT filter expired shares here: the user should
    # always be able to clear an expired share from their view. (The
    # listing/auth queries elsewhere already hide them from access checks.)
    rows = list(
        db.execute(
            select(Recording.id, Recording.uuid)
            .join(RecordingShare, RecordingShare.recording_id == Recording.id)
            .where(
                Recording.uuid.in_(recording_uuids),
                Recording.host_id != user_id,
                RecordingShare.shared_with_user_id == user_id,
            )
        ).all()
    )
    if not rows:
        return []

    rec_ids = [r.id for r in rows]
    db.execute(
        RecordingShare.__table__.delete().where(
            (RecordingShare.recording_id.in_(rec_ids))
            & (RecordingShare.shared_with_user_id == user_id)
        )
    )
    db.commit()
    return [r.uuid for r in rows]


def get_recording_by_uuid(
    db: Session, uuid: str, host_id: int
) -> RecordingRead | None:
    """Resolve a recording the requesting user is allowed to view: either the
    owner, or a recipient on a non-expired `recording_shares` row."""
    now = datetime.utcnow()
    rec = db.execute(
        select(Recording)
        .outerjoin(
            RecordingShare,
            (RecordingShare.recording_id == Recording.id)
            & (RecordingShare.shared_with_user_id == host_id)
            & _share_active(now, RecordingShare),
        )
        .where(
            Recording.uuid == uuid,
            Recording.deleted_at.is_(None),
            (Recording.host_id == host_id)
            | (RecordingShare.shared_with_user_id == host_id),
        )
    ).scalar_one_or_none()
    if rec is None:
        return None

    files = list(
        db.execute(
            select(RecordingFile).where(RecordingFile.recording_id == rec.id)
        ).scalars()
    )
    host = db.execute(select(User).where(User.id == rec.host_id)).scalar_one_or_none()

    # Surface the linked meeting's display id when present so the detail
    # page shows the same `NNN NNNN NNNN` users see in the Previous tab.
    meeting_display: str | None = None
    if rec.meeting_id is not None:
        raw = db.execute(
            select(Meeting.meeting_id).where(Meeting.id == rec.meeting_id)
        ).scalar_one_or_none()
        if raw:
            meeting_display = _format_meeting_id_string(raw)
    return _to_read(rec, files, host, meeting_id_display=meeting_display)


def update_recording_topic(
    db: Session,
    uuid: str,
    host_id: int,
    topic: str | None = None,
    name: str | None = None,
) -> RecordingRead | None:
    """Rename the recording's topic and/or per-recording name.
    Only the owner may rename."""
    rec = db.execute(
        select(Recording).where(
            Recording.uuid == uuid,
            Recording.host_id == host_id,
            Recording.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if rec is None:
        return None
    if topic is not None:
        rec.topic = topic
    if name is not None:
        rec.name = name
    rec.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(rec)
    files = list(
        db.execute(
            select(RecordingFile).where(RecordingFile.recording_id == rec.id)
        ).scalars()
    )
    host = db.execute(select(User).where(User.id == rec.host_id)).scalar_one_or_none()
    return _to_read(rec, files, host)


def recover_recordings(
    db: Session, host_id: int, recording_ids: list[int]
) -> list[int]:
    """Restore trashed recordings owned by the host. Returns the IDs that
    actually transitioned out of trash."""
    if not recording_ids:
        return []

    rows = list(
        db.execute(
            select(Recording.id).where(
                Recording.id.in_(recording_ids),
                Recording.host_id == host_id,
                Recording.in_trash == 1,
                Recording.deleted_at.is_(None),
            )
        ).scalars()
    )
    if not rows:
        return []

    now = datetime.utcnow()
    db.execute(
        update(Recording)
        .where(Recording.id.in_(rows))
        .values(in_trash=0, trashed_at=None, updated_at=now)
    )
    db.execute(
        update(RecordingFile)
        .where(RecordingFile.recording_id.in_(rows))
        .values(in_trash=0, trashed_at=None)
    )
    db.commit()
    return rows


def delete_recordings_permanently(
    db: Session, host_id: int, recording_ids: list[int]
) -> list[int]:
    """Soft-delete (mark deleted_at) trashed recordings owned by the host.
    Only items already in trash can be permanently deleted from this flow."""
    if not recording_ids:
        return []

    rows = list(
        db.execute(
            select(Recording.id).where(
                Recording.id.in_(recording_ids),
                Recording.host_id == host_id,
                Recording.in_trash == 1,
                Recording.deleted_at.is_(None),
            )
        ).scalars()
    )
    if not rows:
        return []

    now = datetime.utcnow()
    db.execute(
        update(Recording)
        .where(Recording.id.in_(rows))
        .values(deleted_at=now, updated_at=now)
    )
    db.commit()
    return rows


def empty_trash(db: Session, host_id: int) -> list[int]:
    """Permanently delete every trashed recording owned by the host."""
    rows = list(
        db.execute(
            select(Recording.id).where(
                Recording.host_id == host_id,
                Recording.in_trash == 1,
                Recording.deleted_at.is_(None),
            )
        ).scalars()
    )
    if not rows:
        return []

    now = datetime.utcnow()
    db.execute(
        update(Recording)
        .where(Recording.id.in_(rows))
        .values(deleted_at=now, updated_at=now)
    )
    db.commit()
    return rows


def trash_recordings(
    db: Session, host_id: int, recording_ids: list[int]
) -> list[int]:
    """Move the given recordings to trash. Only recordings owned by the
    given host that are not already trashed (and not soft-deleted) are
    affected; the returned list contains the IDs that actually transitioned."""
    if not recording_ids:
        return []

    rows = list(
        db.execute(
            select(Recording.id).where(
                Recording.id.in_(recording_ids),
                Recording.host_id == host_id,
                Recording.in_trash == 0,
                Recording.deleted_at.is_(None),
            )
        ).scalars()
    )
    if not rows:
        return []

    now = datetime.utcnow()
    db.execute(
        update(Recording)
        .where(Recording.id.in_(rows))
        .values(in_trash=1, trashed_at=now, updated_at=now)
    )
    db.execute(
        update(RecordingFile)
        .where(RecordingFile.recording_id.in_(rows))
        .values(in_trash=1, trashed_at=now)
    )
    db.commit()
    return rows


def list_trash(db: Session, host_id: int) -> RecordingListResponse:
    rows = list(
        db.execute(
            select(Recording).where(
                Recording.host_id == host_id,
                Recording.in_trash == 1,
                Recording.deleted_at.is_(None),
            )
            .order_by(Recording.trashed_at.desc())
        ).scalars()
    )

    host = db.execute(select(User).where(User.id == host_id)).scalar_one_or_none()
    files_map = _files_by_recording_id(db, [rec.id for rec in rows])

    results = [_to_read(rec, files_map.get(rec.id, []), host) for rec in rows]
    return RecordingListResponse(recordings=results, total=len(results))
