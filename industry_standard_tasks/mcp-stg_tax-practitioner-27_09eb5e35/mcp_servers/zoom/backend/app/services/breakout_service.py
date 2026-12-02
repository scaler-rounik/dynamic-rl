"""Persistence layer for the breakout rooms API."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Iterable

from fastapi import HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.models.breakout import (
    BreakoutRoom,
    BreakoutRoomAssignment,
    BreakoutSession,
)
from app.models.meeting import Meeting, MeetingParticipant
from app.schemas.breakout import (
    AvailableParticipant,
    BreakoutMember,
    BreakoutRoomRead,
    BreakoutSessionRead,
    BreakoutSessionResponse,
)


def _epoch_ms(dt: datetime | None) -> int | None:
    if dt is None:
        return None
    return int(dt.timestamp() * 1000)


def _initial_of(name: str) -> str:
    name = (name or "").strip()
    return name[:1].upper() if name else "?"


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


def _active_session(db: Session, meeting_pk: int) -> BreakoutSession | None:
    return db.execute(
        select(BreakoutSession)
        .where(
            BreakoutSession.meeting_id == meeting_pk,
            BreakoutSession.status != "closed",
        )
        .order_by(BreakoutSession.created_at.desc())
    ).scalar_one_or_none()


def _build_session(
    db: Session, meeting: Meeting, session: BreakoutSession
) -> BreakoutSessionRead:
    rooms = list(
        db.execute(
            select(BreakoutRoom)
            .where(BreakoutRoom.session_id == session.id)
            .order_by(BreakoutRoom.display_order)
        ).scalars()
    )
    room_ids = [r.id for r in rooms]

    assignments_by_room: dict[int, list[BreakoutRoomAssignment]] = defaultdict(list)
    if room_ids:
        for a in db.execute(
            select(BreakoutRoomAssignment).where(
                BreakoutRoomAssignment.room_id.in_(room_ids)
            )
        ).scalars():
            assignments_by_room[a.room_id].append(a)

    participant_ids = {a.participant_id for ar in assignments_by_room.values() for a in ar}
    participants_by_id: dict[int, MeetingParticipant] = {}
    if participant_ids:
        for p in db.execute(
            select(MeetingParticipant).where(
                MeetingParticipant.id.in_(participant_ids)
            )
        ).scalars():
            participants_by_id[p.id] = p

    room_reads: list[BreakoutRoomRead] = []
    for room in rooms:
        members: list[BreakoutMember] = []
        for a in assignments_by_room.get(room.id, []):
            participant = participants_by_id.get(a.participant_id)
            if participant is None:
                continue
            members.append(
                BreakoutMember(
                    participantId=participant.id,
                    userId=participant.user_id,
                    displayName=participant.display_name,
                    role=participant.role,
                    initial=_initial_of(participant.display_name),
                    avatarUrl=None,
                    joinedAt=_epoch_ms(a.joined_at),
                )
            )
        room_reads.append(
            BreakoutRoomRead(
                id=room.id,
                name=room.name,
                displayOrder=room.display_order,
                members=members,
            )
        )

    # Build a per-participant "where am I?" map across the session so the
    # Assign popover knows which checkbox is currently ticked for each room.
    participant_room_map: dict[int, int] = {}
    for room_id, ar in assignments_by_room.items():
        for a in ar:
            participant_room_map[a.participant_id] = room_id

    in_meeting_participants = _list_in_meeting_participants(db, meeting.id)
    available: list[AvailableParticipant] = []
    for p in in_meeting_participants:
        if p.role == "host":
            continue
        available.append(
            AvailableParticipant(
                participantId=p.id,
                userId=p.user_id,
                displayName=p.display_name,
                role=p.role,
                initial=_initial_of(p.display_name),
                assignedRoomId=participant_room_map.get(p.id),
            )
        )

    created_ms = _epoch_ms(session.created_at) or 0
    return BreakoutSessionRead(
        id=session.id,
        meetingId=meeting.meeting_id,
        mode=session.mode,
        status=session.status,
        createdAt=created_ms,
        openedAt=_epoch_ms(session.opened_at),
        closedAt=_epoch_ms(session.closed_at),
        rooms=room_reads,
        availableParticipants=available,
    )


def get_active_session(
    db: Session, meeting_id: str
) -> BreakoutSessionResponse:
    meeting = _resolve_meeting(db, meeting_id)
    session = _active_session(db, meeting.id)
    if session is None:
        return BreakoutSessionResponse(result=None)
    return BreakoutSessionResponse(result=_build_session(db, meeting, session))


def _list_in_meeting_participants(
    db: Session, meeting_pk: int
) -> list[MeetingParticipant]:
    return list(
        db.execute(
            select(MeetingParticipant)
            .where(
                MeetingParticipant.meeting_id == meeting_pk,
                MeetingParticipant.status == "in_meeting",
            )
            .order_by(MeetingParticipant.id)
        ).scalars()
    )


def _close_active_session(db: Session, meeting_pk: int) -> None:
    """Mark any non-closed session as closed (used when Recreate happens)."""
    now = datetime.utcnow()
    sessions = db.execute(
        select(BreakoutSession).where(
            BreakoutSession.meeting_id == meeting_pk,
            BreakoutSession.status != "closed",
        )
    ).scalars()
    for s in sessions:
        s.status = "closed"
        s.closed_at = now


def create_session(
    db: Session,
    *,
    host_id: int,
    meeting_id: str,
    rooms: int,
    mode: int,
) -> BreakoutSessionResponse:
    meeting = _resolve_meeting(db, meeting_id)

    # Replace any prior session — mirrors Zoom's "Recreate" semantics.
    _close_active_session(db, meeting.id)

    session = BreakoutSession(
        meeting_id=meeting.id,
        mode=mode,
        status="not_started",
        created_at=datetime.utcnow(),
        created_by_user_id=host_id,
    )
    db.add(session)
    db.flush()

    rooms = max(1, min(50, int(rooms)))
    room_rows: list[BreakoutRoom] = []
    for i in range(rooms):
        r = BreakoutRoom(
            session_id=session.id,
            display_order=i + 1,
            name=f"Room {i + 1}",
            created_at=datetime.utcnow(),
        )
        db.add(r)
        room_rows.append(r)
    session.next_room_ordinal = rooms + 1
    db.flush()

    if mode == 0:
        # Round-robin auto-assign — but skip the host. The host stays in the
        # main room and picks which breakout to join after Open All Rooms.
        participants = [
            p
            for p in _list_in_meeting_participants(db, meeting.id)
            if p.role != "host"
        ]
        for idx, p in enumerate(participants):
            db.add(
                BreakoutRoomAssignment(
                    room_id=room_rows[idx % len(room_rows)].id,
                    participant_id=p.id,
                    assigned_at=datetime.utcnow(),
                )
            )

    db.commit()
    db.refresh(session)
    return BreakoutSessionResponse(result=_build_session(db, meeting, session))


def _resolve_session(
    db: Session, meeting: Meeting, session_id: int
) -> BreakoutSession:
    session = db.execute(
        select(BreakoutSession).where(
            BreakoutSession.id == session_id,
            BreakoutSession.meeting_id == meeting.id,
        )
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=404, detail="Breakout session not found")
    return session


def add_room(
    db: Session, *, meeting_id: str, session_id: int, name: str | None
) -> BreakoutSessionResponse:
    meeting = _resolve_meeting(db, meeting_id)
    session = _resolve_session(db, meeting, session_id)
    # Use the session's monotonic counter so re-adding after a delete produces
    # the next ordinal (e.g. delete Room 2 + Room 3 of a 3-room session, then
    # Add Room → "Room 4"), rather than recycling deleted ordinals.
    next_order = session.next_room_ordinal
    session.next_room_ordinal = next_order + 1
    db.add(
        BreakoutRoom(
            session_id=session.id,
            display_order=next_order,
            name=name or f"Room {next_order}",
            created_at=datetime.utcnow(),
        )
    )
    db.commit()
    return BreakoutSessionResponse(result=_build_session(db, meeting, session))


def open_all(
    db: Session, *, meeting_id: str, session_id: int
) -> BreakoutSessionResponse:
    meeting = _resolve_meeting(db, meeting_id)
    session = _resolve_session(db, meeting, session_id)
    session.status = "open"
    if session.opened_at is None:
        session.opened_at = datetime.utcnow()
    db.commit()
    return BreakoutSessionResponse(result=_build_session(db, meeting, session))


def close_all(
    db: Session, *, meeting_id: str, session_id: int
) -> BreakoutSessionResponse:
    """Stop the open rooms but keep the session + room layout intact so the
    host can re-open with the same setup. Mirrors Zoom's Close All Rooms
    behaviour: participants return to main, the host stays in the rooms list."""
    meeting = _resolve_meeting(db, meeting_id)
    session = _resolve_session(db, meeting, session_id)
    # Don't resurrect a session that's already been replaced (Recreate). Keeping
    # the closed status preserves the single-active-session invariant relied on
    # by `_active_session.scalar_one_or_none()`.
    if session.status == "closed":
        return BreakoutSessionResponse(
            result=_build_session(db, meeting, session)
        )
    session.status = "not_started"
    session.opened_at = None
    # Reset joined_at on all assignments so a subsequent re-open starts fresh.
    db.execute(
        update(BreakoutRoomAssignment)
        .where(
            BreakoutRoomAssignment.room_id.in_(
                select(BreakoutRoom.id).where(
                    BreakoutRoom.session_id == session.id
                )
            )
        )
        .values(joined_at=None)
    )
    db.commit()
    return BreakoutSessionResponse(result=_build_session(db, meeting, session))


def rename_room(
    db: Session, *, meeting_id: str, session_id: int, room_id: int, name: str
) -> BreakoutSessionResponse:
    meeting = _resolve_meeting(db, meeting_id)
    session = _resolve_session(db, meeting, session_id)
    room = db.execute(
        select(BreakoutRoom).where(
            BreakoutRoom.id == room_id, BreakoutRoom.session_id == session.id
        )
    ).scalar_one_or_none()
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found")
    cleaned = (name or "").strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Name required")
    room.name = cleaned[:255]
    db.commit()
    return BreakoutSessionResponse(result=_build_session(db, meeting, session))


def delete_room(
    db: Session, *, meeting_id: str, session_id: int, room_id: int
) -> BreakoutSessionResponse:
    meeting = _resolve_meeting(db, meeting_id)
    session = _resolve_session(db, meeting, session_id)
    room = db.execute(
        select(BreakoutRoom).where(
            BreakoutRoom.id == room_id, BreakoutRoom.session_id == session.id
        )
    ).scalar_one_or_none()
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found")
    # Preserve the 1..50 invariant — refuse to remove the last room. Users can
    # close the whole session via Close All Rooms instead.
    remaining = db.scalar(
        select(func.count(BreakoutRoom.id)).where(
            BreakoutRoom.session_id == session.id
        )
    )
    if (remaining or 0) <= 1:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete last room; session must have at least one room",
        )
    db.delete(room)
    db.commit()
    return BreakoutSessionResponse(result=_build_session(db, meeting, session))


def unassign_participant(
    db: Session,
    *,
    meeting_id: str,
    session_id: int,
    room_id: int,
    participant_id: int,
) -> BreakoutSessionResponse:
    meeting = _resolve_meeting(db, meeting_id)
    session = _resolve_session(db, meeting, session_id)
    # Scope the delete to this session's rooms — defends against a caller
    # passing a `room_id` that belongs to a different session.
    session_room_ids = select(BreakoutRoom.id).where(
        BreakoutRoom.session_id == session.id
    )
    db.execute(
        delete(BreakoutRoomAssignment).where(
            BreakoutRoomAssignment.room_id == room_id,
            BreakoutRoomAssignment.participant_id == participant_id,
            BreakoutRoomAssignment.room_id.in_(session_room_ids),
        )
    )
    db.commit()
    return BreakoutSessionResponse(result=_build_session(db, meeting, session))


def mark_participant_joined(
    db: Session,
    *,
    meeting_id: str,
    session_id: int,
    participant_id: int,
) -> BreakoutSessionResponse:
    """Stamp `joined_at` on a participant's assignment in this session."""
    meeting = _resolve_meeting(db, meeting_id)
    session = _resolve_session(db, meeting, session_id)
    session_room_ids = select(BreakoutRoom.id).where(
        BreakoutRoom.session_id == session.id
    )
    assignment = db.execute(
        select(BreakoutRoomAssignment).where(
            BreakoutRoomAssignment.participant_id == participant_id,
            BreakoutRoomAssignment.room_id.in_(session_room_ids),
        )
    ).scalar_one_or_none()
    if assignment is None:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if assignment.joined_at is None:
        assignment.joined_at = datetime.utcnow()
        db.commit()
    return BreakoutSessionResponse(result=_build_session(db, meeting, session))


def assign_to_room(
    db: Session,
    *,
    meeting_id: str,
    session_id: int,
    room_id: int,
    participant_ids: Iterable[int],
) -> BreakoutSessionResponse:
    meeting = _resolve_meeting(db, meeting_id)
    session = _resolve_session(db, meeting, session_id)
    room = db.execute(
        select(BreakoutRoom).where(
            BreakoutRoom.id == room_id, BreakoutRoom.session_id == session.id
        )
    ).scalar_one_or_none()
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found")

    pids = list({int(p) for p in participant_ids})
    if not pids:
        return BreakoutSessionResponse(result=_build_session(db, meeting, session))

    # Restrict to participant_ids that actually belong to this meeting — drops
    # foreign / non-existent ids before they reach the assignment table.
    valid_pids = list(
        db.execute(
            select(MeetingParticipant.id).where(
                MeetingParticipant.meeting_id == meeting.id,
                MeetingParticipant.id.in_(pids),
            )
        ).scalars()
    )
    if not valid_pids:
        return BreakoutSessionResponse(result=_build_session(db, meeting, session))

    # Remove any existing assignments for these participants in this session, then
    # insert fresh ones — keeps the "one room per participant per session" invariant.
    session_room_ids = select(BreakoutRoom.id).where(
        BreakoutRoom.session_id == session.id
    )
    db.execute(
        delete(BreakoutRoomAssignment).where(
            BreakoutRoomAssignment.participant_id.in_(valid_pids),
            BreakoutRoomAssignment.room_id.in_(session_room_ids),
        )
    )
    now = datetime.utcnow()
    for pid in valid_pids:
        db.add(
            BreakoutRoomAssignment(
                room_id=room.id, participant_id=pid, assigned_at=now
            )
        )
    db.commit()
    return BreakoutSessionResponse(result=_build_session(db, meeting, session))
