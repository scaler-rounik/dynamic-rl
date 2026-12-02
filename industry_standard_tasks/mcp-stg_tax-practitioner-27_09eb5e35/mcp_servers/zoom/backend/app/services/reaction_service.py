"""Meeting reactions: persist and fetch ephemeral reaction events."""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.meeting import Meeting, MeetingParticipant, MeetingReaction
from app.schemas.meeting import ReactionRead

# Reactions float on the stage for this many seconds. The "recent" endpoint
# returns anything created within this window so any newly-mounted client
# catches in-flight reactions on first poll.
REACTION_TTL_SECONDS = 3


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


def _to_read(r: MeetingReaction) -> ReactionRead:
    return ReactionRead(
        id=r.id,
        meeting_id=r.meeting_id,
        participant_id=r.participant_id,
        user_id=r.user_id,
        sender_name=r.sender_name,
        emoji=r.emoji,
        created_at=r.created_at.isoformat(),
    )


def create_reaction(
    db: Session,
    meeting_id: str,
    user_id: int,
    emoji: str,
) -> ReactionRead:
    meeting = _resolve_meeting(db, meeting_id)
    sender = db.execute(
        select(MeetingParticipant).where(
            MeetingParticipant.meeting_id == meeting.id,
            MeetingParticipant.user_id == user_id,
            MeetingParticipant.status == "in_meeting",
        )
    ).scalar_one_or_none()
    if sender is None:
        raise HTTPException(
            status_code=403, detail="Sender is not an active participant"
        )

    row = MeetingReaction(
        meeting_id=meeting.id,
        participant_id=sender.id,
        user_id=user_id,
        sender_name=sender.display_name,
        emoji=emoji,
        created_at=datetime.utcnow(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_read(row)


def list_recent_reactions(db: Session, meeting_id: str) -> list[ReactionRead]:
    meeting = _resolve_meeting(db, meeting_id)
    cutoff = datetime.utcnow() - timedelta(seconds=REACTION_TTL_SECONDS)
    rows = list(
        db.execute(
            select(MeetingReaction)
            .where(
                MeetingReaction.meeting_id == meeting.id,
                MeetingReaction.created_at >= cutoff,
            )
            .order_by(MeetingReaction.created_at.asc(), MeetingReaction.id.asc())
        ).scalars()
    )
    return [_to_read(r) for r in rows]
