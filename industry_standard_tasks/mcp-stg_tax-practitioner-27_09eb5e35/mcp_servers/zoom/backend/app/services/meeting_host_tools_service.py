"""Host tools persistence and authorization helpers."""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.meeting import Meeting, MeetingParticipant
from app.schemas.meeting import MeetingHostToolsRead, MeetingHostToolsUpdate


_HOST_TOOL_FIELD_MAP: dict[str, str] = {
    "lockMeeting": "host_tools_lock_meeting",
    "waitingRoom": "host_tools_waiting_room",
    "hideProfilePictures": "host_tools_hide_profile_pictures",
    "allowShareScreen": "host_tools_allow_share_screen",
    "allowChat": "host_tools_allow_chat",
    "allowRenameThemselves": "host_tools_allow_rename",
    "allowUnmuteThemselves": "host_tools_allow_unmute",
    "allowStartVideo": "host_tools_allow_start_video",
    "allowShareWhiteboards": "host_tools_allow_share_whiteboards",
    "allowRequestCloudRecording": "host_tools_allow_request_cloud_recording",
}

_HOST_TOOL_PRIVILEGED_ROLES = {"co-host", "co_host", "moderator"}


def _resolve_meeting_pk(db: Session, meeting_id: str) -> Meeting:
    meeting = db.execute(
        select(Meeting).where(Meeting.meeting_id == meeting_id)
    ).scalar_one_or_none()
    if meeting is None:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return meeting


def _host_tools_to_read(meeting: Meeting) -> MeetingHostToolsRead:
    return MeetingHostToolsRead(
        lockMeeting=bool(meeting.host_tools_lock_meeting),
        waitingRoom=bool(meeting.host_tools_waiting_room),
        hideProfilePictures=bool(meeting.host_tools_hide_profile_pictures),
        allowShareScreen=bool(meeting.host_tools_allow_share_screen),
        allowChat=bool(meeting.host_tools_allow_chat),
        allowRenameThemselves=bool(meeting.host_tools_allow_rename),
        allowUnmuteThemselves=bool(meeting.host_tools_allow_unmute),
        allowStartVideo=bool(meeting.host_tools_allow_start_video),
        allowShareWhiteboards=bool(meeting.host_tools_allow_share_whiteboards),
        allowRequestCloudRecording=bool(
            meeting.host_tools_allow_request_cloud_recording
        ),
    )


def _participant_for_user(
    db: Session, meeting_pk: int, user_id: int
) -> MeetingParticipant | None:
    return db.execute(
        select(MeetingParticipant).where(
            MeetingParticipant.meeting_id == meeting_pk,
            MeetingParticipant.user_id == user_id,
        )
    ).scalar_one_or_none()


def _can_manage_host_tools(
    meeting: Meeting, user_id: int, participant: MeetingParticipant | None
) -> bool:
    return meeting.host_id == user_id or (
        participant is not None
        and participant.status == "in_meeting"
        and participant.role in _HOST_TOOL_PRIVILEGED_ROLES
    )


def get_meeting_host_tools(
    db: Session, meeting_id: str, user_id: int
) -> MeetingHostToolsRead:
    meeting = _resolve_meeting_pk(db, meeting_id)
    participant = _participant_for_user(db, meeting.id, user_id)
    if not _can_manage_host_tools(meeting, user_id, participant):
        raise HTTPException(
            status_code=403, detail="Only the host or co-host can view Host tools"
        )
    return _host_tools_to_read(meeting)


def get_meeting_host_tools_public(
    db: Session, meeting_id: str, user_id: int
) -> MeetingHostToolsRead:
    meeting = _resolve_meeting_pk(db, meeting_id)
    participant = _participant_for_user(db, meeting.id, user_id)
    if meeting.host_id != user_id and (
        participant is None or participant.status != "in_meeting"
    ):
        raise HTTPException(
            status_code=403,
            detail="Only active meeting participants can view Host tools",
        )
    return _host_tools_to_read(meeting)


def update_meeting_host_tools(
    db: Session, meeting_id: str, user_id: int, payload: MeetingHostToolsUpdate
) -> MeetingHostToolsRead:
    meeting = _resolve_meeting_pk(db, meeting_id)
    participant = _participant_for_user(db, meeting.id, user_id)
    if not _can_manage_host_tools(meeting, user_id, participant):
        raise HTTPException(
            status_code=403, detail="Only the host or co-host can update Host tools"
        )

    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        column = _HOST_TOOL_FIELD_MAP.get(key)
        if column is not None and value is not None:
            setattr(meeting, column, 1 if value else 0)
    meeting.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(meeting)
    return _host_tools_to_read(meeting)
