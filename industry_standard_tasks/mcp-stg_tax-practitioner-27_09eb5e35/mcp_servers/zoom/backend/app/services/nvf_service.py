"""Persistent non-verbal feedback (NVF) status for meeting participants.

Unlike reactions (which are transient floating events), NVF is a status flag
that stays on a participant until cleared. The popup buttons toggle it.
"""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.meeting import Meeting, MeetingParticipant
from app.schemas.meeting import ParticipantRead


def _resolve_meeting(db: Session, meeting_id: str) -> Meeting:
    meeting = db.execute(
        select(Meeting).where(
            Meeting.meeting_id == meeting_id,
            Meeting.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if meeting is None:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return meeting


def _to_read(p: MeetingParticipant) -> ParticipantRead:
    return ParticipantRead(
        id=p.id,
        meeting_id=p.meeting_id,
        user_id=p.user_id,
        display_name=p.display_name,
        role=p.role,
        status=p.status,
        mic_on=bool(p.mic_on),
        video_on=bool(p.video_on),
        pinned=bool(p.pinned),
        nvf_status=p.nvf_status,  # type: ignore[arg-type]
        join_time=p.join_time.isoformat() if p.join_time else None,
        leave_time=p.leave_time.isoformat() if p.leave_time else None,
    )


def set_nvf_status(
    db: Session,
    meeting_id: str,
    user_id: int,
    kind: str | None,
) -> ParticipantRead:
    meeting = _resolve_meeting(db, meeting_id)
    participant = db.execute(
        select(MeetingParticipant).where(
            MeetingParticipant.meeting_id == meeting.id,
            MeetingParticipant.user_id == user_id,
            MeetingParticipant.status == "in_meeting",
        )
    ).scalar_one_or_none()
    if participant is None:
        raise HTTPException(
            status_code=403, detail="Sender is not an active participant"
        )

    participant.nvf_status = kind
    db.commit()
    db.refresh(participant)
    return _to_read(participant)
