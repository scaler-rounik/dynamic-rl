"""HTTP endpoints for meeting CRUD."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.config import settings
from app.schemas.meeting import (
    InstantMeetingResponse,
    MeetingCreate,
    MeetingHostState,
    MeetingHostToolsRead,
    MeetingHostToolsUpdate,
    MeetingRead,
    MeetingUpdate,
    MessageCreate,
    MessageRead,
    MessageUpdate,
    NvfStatusUpdate,
    ParticipantRead,
    ParticipantStateUpdate,
    ReactionCreate,
    ReactionRead,
)
from app.services import meeting_service
from app.services import nvf_service
from app.services import reaction_service

router = APIRouter(prefix="/v1/meetings", tags=["meetings"])


@router.get("", response_model=list[MeetingRead])
def list_meetings(db: Session = Depends(get_db)) -> list[MeetingRead]:
    return meeting_service.list_meetings(db, host_id=settings.current_user_id)


@router.get("/trashcan/list", response_model=list[MeetingRead])
def list_trashed(db: Session = Depends(get_db)) -> list[MeetingRead]:
    return meeting_service.list_trashed_meetings(db, host_id=settings.current_user_id)


@router.delete("/trashcan/list", status_code=status.HTTP_204_NO_CONTENT)
def delete_all_trashed(db: Session = Depends(get_db)) -> Response:
    meeting_service.permanently_delete_all_trashed(db, host_id=settings.current_user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/trashcan/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT)
def permanently_delete(meeting_id: str, db: Session = Depends(get_db)) -> Response:
    if not meeting_service.permanently_delete_meeting(db, meeting_id, host_id=settings.current_user_id):
        raise HTTPException(status_code=404, detail="Meeting not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{meeting_id}/recover", response_model=MeetingRead)
def recover(meeting_id: str, db: Session = Depends(get_db)) -> MeetingRead:
    meeting = meeting_service.recover_meeting(db, meeting_id, host_id=settings.current_user_id)
    if meeting is None:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return meeting


@router.post("", response_model=MeetingRead, status_code=status.HTTP_201_CREATED)
def create_meeting(
    payload: MeetingCreate, db: Session = Depends(get_db)
) -> MeetingRead:
    return meeting_service.create_meeting(
        db, payload, host_id=settings.current_user_id
    )


@router.get("/{meeting_id}", response_model=MeetingRead)
def get_meeting(meeting_id: str, db: Session = Depends(get_db)) -> MeetingRead:
    meeting = meeting_service.get_meeting(db, meeting_id, host_id=settings.current_user_id)
    if meeting is None:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return meeting


@router.patch("/{meeting_id}", response_model=MeetingRead)
def update_meeting(
    meeting_id: str, payload: MeetingUpdate, db: Session = Depends(get_db)
) -> MeetingRead:
    meeting = meeting_service.update_meeting(
        db, meeting_id, payload, host_id=settings.current_user_id
    )
    if meeting is None:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return meeting


@router.delete("/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_meeting(meeting_id: str, db: Session = Depends(get_db)) -> Response:
    if not meeting_service.delete_meeting(db, meeting_id, host_id=settings.current_user_id):
        raise HTTPException(status_code=404, detail="Meeting not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/instant", response_model=InstantMeetingResponse, status_code=status.HTTP_201_CREATED)
def start_instant_meeting(db: Session = Depends(get_db)) -> InstantMeetingResponse:
    return meeting_service.create_instant_meeting(db, host_id=settings.current_user_id)


@router.post("/{meeting_id}/join", response_model=ParticipantRead)
def join_meeting(meeting_id: str, db: Session = Depends(get_db)) -> ParticipantRead:
    return meeting_service.join_meeting(
        db, meeting_id, user_id=settings.current_user_id
    )


@router.patch("/{meeting_id}/participant/state", response_model=ParticipantRead)
def update_participant_state(
    meeting_id: str,
    payload: ParticipantStateUpdate,
    db: Session = Depends(get_db),
) -> ParticipantRead:
    return meeting_service.update_participant_state(
        db,
        meeting_id,
        user_id=settings.current_user_id,
        mic_on=payload.mic_on,
        video_on=payload.video_on,
        pinned=payload.pinned,
        display_name=payload.display_name,
    )


@router.post("/{meeting_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
def leave_meeting(meeting_id: str, db: Session = Depends(get_db)) -> Response:
    meeting_service.leave_meeting(
        db, meeting_id, user_id=settings.current_user_id
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{meeting_id}/end", status_code=status.HTTP_204_NO_CONTENT)
def end_meeting_for_all(meeting_id: str, db: Session = Depends(get_db)) -> Response:
    meeting_service.end_meeting_for_all(
        db, meeting_id, host_id=settings.current_user_id
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{meeting_id}/mute-all", response_model=list[ParticipantRead])
def mute_all(meeting_id: str, db: Session = Depends(get_db)) -> list[ParticipantRead]:
    return meeting_service.mute_all_participants(
        db, meeting_id, host_id=settings.current_user_id
    )


@router.patch(
    "/{meeting_id}/participants/{participant_id}/state",
    response_model=ParticipantRead,
)
def host_update_participant(
    meeting_id: str,
    participant_id: int,
    payload: ParticipantStateUpdate,
    db: Session = Depends(get_db),
) -> ParticipantRead:
    return meeting_service.set_participant_state_by_id(
        db,
        meeting_id,
        host_id=settings.current_user_id,
        participant_id=participant_id,
        mic_on=payload.mic_on,
        video_on=payload.video_on,
        pinned=payload.pinned,
        display_name=payload.display_name,
    )


@router.post(
    "/{meeting_id}/participants/{participant_id}/remove",
    status_code=status.HTTP_204_NO_CONTENT,
)
def host_remove_participant(
    meeting_id: str, participant_id: int, db: Session = Depends(get_db)
) -> Response:
    meeting_service.remove_participant_by_id(
        db,
        meeting_id,
        host_id=settings.current_user_id,
        participant_id=participant_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{meeting_id}/participants/{participant_id}/make-host",
    response_model=list[ParticipantRead],
)
def make_host(
    meeting_id: str, participant_id: int, db: Session = Depends(get_db)
) -> list[ParticipantRead]:
    return meeting_service.transfer_host_to_participant(
        db,
        meeting_id,
        host_id=settings.current_user_id,
        participant_id=participant_id,
    )


@router.post(
    "/{meeting_id}/participants/{participant_id}/make-co-host",
    response_model=ParticipantRead,
)
def make_co_host(
    meeting_id: str, participant_id: int, db: Session = Depends(get_db)
) -> ParticipantRead:
    return meeting_service.make_participant_co_host(
        db,
        meeting_id,
        host_id=settings.current_user_id,
        participant_id=participant_id,
    )


@router.get("/{meeting_id}/host-state", response_model=MeetingHostState)
def get_host_state(meeting_id: str, db: Session = Depends(get_db)) -> MeetingHostState:
    state = meeting_service.get_meeting_host_state(db, meeting_id)
    return MeetingHostState(**state)


@router.get("/{meeting_id}/host-tools", response_model=MeetingHostToolsRead)
def get_host_tools(
    meeting_id: str, db: Session = Depends(get_db)
) -> MeetingHostToolsRead:
    return meeting_service.get_meeting_host_tools(
        db, meeting_id, user_id=settings.current_user_id
    )


@router.get("/{meeting_id}/host-tools/public", response_model=MeetingHostToolsRead)
def get_host_tools_public(
    meeting_id: str, db: Session = Depends(get_db)
) -> MeetingHostToolsRead:
    return meeting_service.get_meeting_host_tools_public(
        db, meeting_id, user_id=settings.current_user_id
    )


@router.patch("/{meeting_id}/host-tools", response_model=MeetingHostToolsRead)
def update_host_tools(
    meeting_id: str,
    payload: MeetingHostToolsUpdate,
    db: Session = Depends(get_db),
) -> MeetingHostToolsRead:
    return meeting_service.update_meeting_host_tools(
        db, meeting_id, user_id=settings.current_user_id, payload=payload
    )


@router.post(
    "/{meeting_id}/reclaim-host", response_model=list[ParticipantRead]
)
def reclaim_host(
    meeting_id: str, db: Session = Depends(get_db)
) -> list[ParticipantRead]:
    return meeting_service.reclaim_host(
        db, meeting_id, user_id=settings.current_user_id
    )


@router.post(
    "/{meeting_id}/participants/{participant_id}/withdraw-co-host",
    response_model=ParticipantRead,
)
def withdraw_co_host(
    meeting_id: str, participant_id: int, db: Session = Depends(get_db)
) -> ParticipantRead:
    return meeting_service.withdraw_co_host(
        db,
        meeting_id,
        host_id=settings.current_user_id,
        participant_id=participant_id,
    )


@router.get("/{meeting_id}/participants", response_model=list[ParticipantRead])
def list_participants(
    meeting_id: str, db: Session = Depends(get_db)
) -> list[ParticipantRead]:
    return meeting_service.list_participants(db, meeting_id)


@router.get("/{meeting_id}/messages", response_model=list[MessageRead])
def list_messages(
    meeting_id: str, db: Session = Depends(get_db)
) -> list[MessageRead]:
    return meeting_service.list_messages(db, meeting_id)


@router.post(
    "/{meeting_id}/messages",
    response_model=MessageRead,
    status_code=status.HTTP_201_CREATED,
)
def create_message(
    meeting_id: str,
    payload: MessageCreate,
    db: Session = Depends(get_db),
) -> MessageRead:
    return meeting_service.create_message(
        db,
        meeting_id,
        user_id=settings.current_user_id,
        body=payload.body,
        recipient=payload.recipient,
        parent_id=payload.parent_id,
    )


@router.patch(
    "/{meeting_id}/messages/{message_id}",
    response_model=MessageRead,
)
def update_message(
    meeting_id: str,
    message_id: int,
    payload: MessageUpdate,
    db: Session = Depends(get_db),
) -> MessageRead:
    return meeting_service.update_message(
        db,
        meeting_id,
        message_id=message_id,
        user_id=settings.current_user_id,
        body=payload.body,
    )


@router.delete(
    "/{meeting_id}/messages/{message_id}",
    response_model=MessageRead,
)
def delete_message(
    meeting_id: str,
    message_id: int,
    db: Session = Depends(get_db),
) -> MessageRead:
    return meeting_service.delete_message(
        db,
        meeting_id,
        message_id=message_id,
        user_id=settings.current_user_id,
    )


@router.post(
    "/{meeting_id}/reactions",
    response_model=ReactionRead,
    status_code=status.HTTP_201_CREATED,
)
def create_reaction(
    meeting_id: str,
    payload: ReactionCreate,
    db: Session = Depends(get_db),
) -> ReactionRead:
    return reaction_service.create_reaction(
        db,
        meeting_id,
        user_id=settings.current_user_id,
        emoji=payload.emoji,
    )


@router.get(
    "/{meeting_id}/reactions/recent",
    response_model=list[ReactionRead],
)
def list_recent_reactions(
    meeting_id: str, db: Session = Depends(get_db)
) -> list[ReactionRead]:
    return reaction_service.list_recent_reactions(db, meeting_id)


@router.patch(
    "/{meeting_id}/participant/nvf",
    response_model=ParticipantRead,
)
def set_nvf_status(
    meeting_id: str,
    payload: NvfStatusUpdate,
    db: Session = Depends(get_db),
) -> ParticipantRead:
    return nvf_service.set_nvf_status(
        db,
        meeting_id,
        user_id=settings.current_user_id,
        kind=payload.kind,
    )
