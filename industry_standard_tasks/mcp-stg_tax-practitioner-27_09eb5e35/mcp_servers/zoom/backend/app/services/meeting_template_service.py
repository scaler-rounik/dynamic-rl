"""Persistence layer for the meeting templates API."""

from __future__ import annotations

import json
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.meeting import Meeting
from app.models.meeting_template import MeetingTemplate
from app.schemas.meeting import MeetingTemplateRead, MeetingTemplateSettings


def _parse_settings(raw: str | None) -> MeetingTemplateSettings:
    if not raw:
        return MeetingTemplateSettings()
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return MeetingTemplateSettings()
    if not isinstance(data, dict):
        return MeetingTemplateSettings()
    # Coerce 0/1 ints into booleans for boolean-typed fields. Pydantic does
    # this for us when the input is exactly True/False/0/1; passing it through
    # model_validate leaves anything unrecognised as None.
    return MeetingTemplateSettings.model_validate(data)


def _utc_iso(value: datetime) -> str:
    """Return an ISO timestamp with a 'Z' suffix so the browser knows it is UTC.
    SQLAlchemy gives us naive datetimes (we stored datetime.utcnow), but a
    naive ISO string is parsed as local time by Date(), which makes 'Modify
    Time' look like it's in the wrong timezone."""
    return value.isoformat() + "Z"


def _to_read(row: MeetingTemplate) -> MeetingTemplateRead:
    return MeetingTemplateRead(
        id=row.id,
        name=row.name,
        is_system=bool(row.is_system),
        created_at=_utc_iso(row.created_at),
        updated_at=_utc_iso(row.updated_at),
        settings=_parse_settings(row.settings_json),
    )


def list_templates(db: Session, user_id: int) -> list[MeetingTemplateRead]:
    rows = list(
        db.execute(
            select(MeetingTemplate)
            .where(
                MeetingTemplate.deleted_at.is_(None),
                (MeetingTemplate.user_id == user_id) | (MeetingTemplate.is_system == 1),
            )
            .order_by(MeetingTemplate.is_system.asc(), MeetingTemplate.updated_at.desc())
        ).scalars()
    )
    return [_to_read(r) for r in rows]


def _serialize_meeting_settings(meeting: Meeting) -> str:
    """Capture the meeting fields that make sense as a reusable template."""
    settings = {
        "topic": meeting.topic,
        "description": meeting.description or "",
        "duration_minutes": meeting.duration_minutes,
        "time_zone": meeting.time_zone,
        "passcode": meeting.passcode,
        "host_video_on": int(meeting.host_video_on),
        "participant_video_on": int(meeting.participant_video_on),
        "my_notes_share": int(meeting.my_notes_share),
        "meeting_chat_continuous": int(meeting.meeting_chat_continuous),
        "audio_options": meeting.audio_options,
        "encryption": meeting.encryption,
        "join_before_host": int(meeting.join_before_host),
        "mute_upon_entry": int(meeting.mute_upon_entry),
        "auto_recording": meeting.auto_recording,
        "waiting_room": int(meeting.waiting_room),
        "alternative_hosts": meeting.alternative_hosts or "",
        "registration_required": int(meeting.registration_required),
    }
    return json.dumps(settings)


def create_template(
    db: Session, *, user_id: int, name: str, meeting_id: str | None
) -> MeetingTemplateRead:
    name = name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Template name is required")

    existing = db.execute(
        select(MeetingTemplate).where(
            MeetingTemplate.user_id == user_id,
            MeetingTemplate.name == name,
            MeetingTemplate.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="A template with this name already exists")

    settings_json = "{}"
    if meeting_id:
        meeting = db.execute(
            select(Meeting).where(
                Meeting.meeting_id == meeting_id,
                Meeting.host_id == user_id,
                Meeting.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if meeting is None:
            raise HTTPException(status_code=404, detail="Meeting not found")
        settings_json = _serialize_meeting_settings(meeting)

    row = MeetingTemplate(
        user_id=user_id,
        name=name,
        settings_json=settings_json,
        is_system=0,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_read(row)


def delete_template(db: Session, *, user_id: int, template_id: int) -> bool:
    row = db.execute(
        select(MeetingTemplate).where(
            MeetingTemplate.id == template_id,
            MeetingTemplate.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if row is None:
        return False
    if row.is_system:
        raise HTTPException(status_code=403, detail="System templates cannot be deleted")
    if row.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not allowed to delete this template")
    row.deleted_at = datetime.utcnow()
    db.commit()
    return True
