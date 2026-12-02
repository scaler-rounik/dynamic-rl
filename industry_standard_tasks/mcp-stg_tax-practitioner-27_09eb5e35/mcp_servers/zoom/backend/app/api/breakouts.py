"""HTTP endpoints for breakout rooms."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.config import settings
from app.schemas.breakout import (
    AddRoomRequest,
    AssignRoomRequest,
    BreakoutSessionResponse,
    CreateBreakoutSessionRequest,
    RenameRoomRequest,
)
from app.services import breakout_service

router = APIRouter(prefix="/rest/meeting", tags=["breakouts"])


@router.get("/{meeting_id}/breakouts/current", response_model=BreakoutSessionResponse)
def get_current_breakout_session(
    meeting_id: str, db: Session = Depends(get_db)
) -> BreakoutSessionResponse:
    return breakout_service.get_active_session(db, meeting_id=meeting_id)


@router.post("/{meeting_id}/breakouts", response_model=BreakoutSessionResponse)
def create_breakout_session(
    meeting_id: str,
    payload: CreateBreakoutSessionRequest,
    db: Session = Depends(get_db),
) -> BreakoutSessionResponse:
    return breakout_service.create_session(
        db,
        host_id=settings.current_user_id,
        meeting_id=meeting_id,
        rooms=payload.rooms,
        mode=payload.mode,
    )


@router.post(
    "/{meeting_id}/breakouts/{session_id}/rooms",
    response_model=BreakoutSessionResponse,
)
def add_breakout_room(
    meeting_id: str,
    session_id: int,
    payload: AddRoomRequest,
    db: Session = Depends(get_db),
) -> BreakoutSessionResponse:
    return breakout_service.add_room(
        db, meeting_id=meeting_id, session_id=session_id, name=payload.name
    )


@router.post(
    "/{meeting_id}/breakouts/{session_id}/open",
    response_model=BreakoutSessionResponse,
)
def open_breakout_rooms(
    meeting_id: str, session_id: int, db: Session = Depends(get_db)
) -> BreakoutSessionResponse:
    return breakout_service.open_all(
        db, meeting_id=meeting_id, session_id=session_id
    )


@router.post(
    "/{meeting_id}/breakouts/{session_id}/close",
    response_model=BreakoutSessionResponse,
)
def close_breakout_rooms(
    meeting_id: str, session_id: int, db: Session = Depends(get_db)
) -> BreakoutSessionResponse:
    return breakout_service.close_all(
        db, meeting_id=meeting_id, session_id=session_id
    )


@router.post(
    "/{meeting_id}/breakouts/{session_id}/participants/{participant_id}/join",
    response_model=BreakoutSessionResponse,
)
def participant_join(
    meeting_id: str,
    session_id: int,
    participant_id: int,
    db: Session = Depends(get_db),
) -> BreakoutSessionResponse:
    return breakout_service.mark_participant_joined(
        db,
        meeting_id=meeting_id,
        session_id=session_id,
        participant_id=participant_id,
    )


@router.patch(
    "/{meeting_id}/breakouts/{session_id}/rooms/{room_id}",
    response_model=BreakoutSessionResponse,
)
def rename_breakout_room(
    meeting_id: str,
    session_id: int,
    room_id: int,
    payload: RenameRoomRequest,
    db: Session = Depends(get_db),
) -> BreakoutSessionResponse:
    return breakout_service.rename_room(
        db,
        meeting_id=meeting_id,
        session_id=session_id,
        room_id=room_id,
        name=payload.name,
    )


@router.delete(
    "/{meeting_id}/breakouts/{session_id}/rooms/{room_id}",
    response_model=BreakoutSessionResponse,
)
def delete_breakout_room(
    meeting_id: str,
    session_id: int,
    room_id: int,
    db: Session = Depends(get_db),
) -> BreakoutSessionResponse:
    return breakout_service.delete_room(
        db,
        meeting_id=meeting_id,
        session_id=session_id,
        room_id=room_id,
    )


@router.delete(
    "/{meeting_id}/breakouts/{session_id}/rooms/{room_id}/members/{participant_id}",
    response_model=BreakoutSessionResponse,
)
def unassign_breakout_member(
    meeting_id: str,
    session_id: int,
    room_id: int,
    participant_id: int,
    db: Session = Depends(get_db),
) -> BreakoutSessionResponse:
    return breakout_service.unassign_participant(
        db,
        meeting_id=meeting_id,
        session_id=session_id,
        room_id=room_id,
        participant_id=participant_id,
    )


@router.post(
    "/{meeting_id}/breakouts/{session_id}/rooms/{room_id}/assign",
    response_model=BreakoutSessionResponse,
)
def assign_room(
    meeting_id: str,
    session_id: int,
    room_id: int,
    payload: AssignRoomRequest,
    db: Session = Depends(get_db),
) -> BreakoutSessionResponse:
    return breakout_service.assign_to_room(
        db,
        meeting_id=meeting_id,
        session_id=session_id,
        room_id=room_id,
        participant_ids=payload.participantIds,
    )
