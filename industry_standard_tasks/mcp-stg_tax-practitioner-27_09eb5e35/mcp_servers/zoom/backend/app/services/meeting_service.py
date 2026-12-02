"""Persistence layer for the meetings API."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import ColumnElement, delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.models.breakout import BreakoutRoomAssignment
from app.models.meeting import (
    Meeting,
    MeetingInterpretation,
    MeetingInvitee,
    MeetingMessage,
    MeetingParticipant,
)
from app.models.user import User
from app.schemas.employee import InviteeRef
from app.schemas.meeting import (
    InstantMeetingResponse,
    LanguageInterpreter,
    MeetingCreate,
    MeetingRead,
    MeetingUpdate,
    MessageRead,
    ParticipantRead,
    RecurrenceRule,
    SignLanguageChannel,
)
from app.services.meeting_host_tools_service import (
    _can_manage_host_tools,
    _participant_for_user,
    get_meeting_host_tools,
    get_meeting_host_tools_public,
    update_meeting_host_tools,
)


# mic_on, video_on assigned in this order to the 3 randomly-picked users
_FAKE_STATE_PATTERN: list[tuple[int, int]] = [
    (1, 0),
    (0, 1),
    (1, 1),
]

@dataclass(frozen=True)
class _FakeMessage:
    body: str
    participant_idx: int
    parent_idx: int | None = None


# 8 top-level (indices 0..7) followed by 3 replies referencing earlier indices.
_FAKE_MESSAGES: list[_FakeMessage] = [
    _FakeMessage("Good morning everyone — joining now.", 0),
    _FakeMessage(
        "Apologies for the slight delay, joining from the next session.", 1
    ),
    _FakeMessage("Audio and video are working well on my end.", 2),
    _FakeMessage(
        "I'll share the agenda in the chat shortly for everyone's reference.", 0
    ),
    _FakeMessage(
        "Could someone please re-share the link to last week's design review deck?",
        1,
    ),
    _FakeMessage(
        "Happy to support the Friday release — I can help review the open PRs "
        "tomorrow morning.",
        2,
    ),
    _FakeMessage(
        "I'll capture meeting notes and circulate a summary right after the call.",
        0,
    ),
    _FakeMessage(
        "Quick question on the Q3 roadmap — would you prefer to cover it now or "
        "in the follow-up?",
        1,
    ),
    _FakeMessage(
        "Just shared it above — please let me know if access works.",
        2,
        parent_idx=4,
    ),
    _FakeMessage("Thanks for organising this.", 1, parent_idx=0),
    _FakeMessage("Agreed — adding it to the action items.", 0, parent_idx=5),
]

_PALETTE = [
    "#007c7c", "#b36200", "#1a73e8", "#c41d4d", "#5e4fa2",
    "#2d8a3e", "#d97706", "#6d28d9", "#0891b2", "#be185d",
]


def _fallback_color(name: str) -> str:
    seed = sum(ord(c) for c in name) if name else 0
    return _PALETTE[seed % len(_PALETTE)]


def _parse_recurrence(rule_json: str | None) -> RecurrenceRule | None:
    if not rule_json:
        return None
    try:
        return RecurrenceRule.model_validate(json.loads(rule_json))
    except (json.JSONDecodeError, ValueError):
        return None


def _serialize_recurrence(rule: RecurrenceRule | None) -> str | None:
    if rule is None:
        return None
    return rule.model_dump_json(exclude_none=False)


def _parse_country_codes(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    return [str(item) for item in data if isinstance(item, str)]


def _serialize_country_codes(codes: list[str]) -> str | None:
    if not codes:
        return None
    return json.dumps(codes)


def _generate_meeting_id() -> str:
    return "".join(str(random.randint(0, 9)) for _ in range(11))


def _combine_start(date: str, time: str, ampm: str) -> datetime | None:
    """`MM/DD/YYYY` + `h:mm` + `AM/PM` -> datetime."""
    try:
        mm, dd, yyyy = (int(p) for p in date.split("/"))
        h_str, m_str = time.split(":")
        hour = int(h_str)
        minute = int(m_str)
    except (ValueError, AttributeError):
        return None
    if ampm == "PM" and hour < 12:
        hour += 12
    if ampm == "AM" and hour == 12:
        hour = 0
    try:
        return datetime(yyyy, mm, dd, hour, minute)
    except ValueError:
        return None


def _require_start(date: str, time: str, ampm: str) -> datetime:
    dt = _combine_start(date, time, ampm)
    if dt is None:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid date or time: date={date!r} time={time!r} ampm={ampm!r}",
        )
    return dt


def _split_start(dt: datetime | None) -> tuple[str, str, str]:
    """datetime -> (`MM/DD/YYYY`, `h:mm`, `AM/PM`). Empty strings if unset."""
    if dt is None:
        return "", "", "AM"
    ampm = "PM" if dt.hour >= 12 else "AM"
    hour12 = dt.hour % 12 or 12
    date = f"{dt.month:02d}/{dt.day:02d}/{dt.year:04d}"
    time = f"{hour12}:{dt.minute:02d}"
    return date, time, ampm


def _build_color_map(db: Session, emails: list[str]) -> dict[str, str]:
    """Single query that maps invitee emails (lowercased) -> avatar color."""
    normalized = [e.lower() for e in emails if e]
    if not normalized:
        return {}
    rows = db.execute(
        select(User.email, User.avatar_initials_color).where(
            User.email.in_(normalized)
        )
    ).all()
    return {email.lower(): color for email, color in rows if color}


def _resolve_invitee_ref(invitee: MeetingInvitee, color_map: dict[str, str]) -> InviteeRef:
    name = invitee.name or invitee.email or ""
    email = invitee.email or ""
    color = color_map.get(email.lower()) if email else None
    return InviteeRef(name=name, email=email, avatarColor=color or _fallback_color(name))


def _parse_interpreter_languages(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if not isinstance(parsed, list):
        return []
    return [str(x) for x in parsed]


def _load_interpreters(
    db: Session, meeting_pk: int
) -> tuple[list[LanguageInterpreter], list[SignLanguageChannel]]:
    rows = list(
        db.execute(
            select(MeetingInterpretation)
            .where(MeetingInterpretation.meeting_id == meeting_pk)
            .order_by(MeetingInterpretation.id)
        ).scalars()
    )
    languages: list[LanguageInterpreter] = []
    signs: list[SignLanguageChannel] = []
    for row in rows:
        langs = _parse_interpreter_languages(row.languages_json)
        if row.is_sign_language:
            signs.append(
                SignLanguageChannel(
                    email=row.interpreter_email or "",
                    language=langs[0] if langs else "",
                )
            )
        else:
            languages.append(
                LanguageInterpreter(
                    email=row.interpreter_email or "",
                    languageA=langs[0] if len(langs) > 0 else "",
                    languageB=langs[1] if len(langs) > 1 else "",
                )
            )
    return languages, signs


def _replace_interpreters(
    db: Session,
    meeting_pk: int,
    languages: list[LanguageInterpreter],
    signs: list[SignLanguageChannel],
) -> None:
    db.query(MeetingInterpretation).filter(
        MeetingInterpretation.meeting_id == meeting_pk
    ).delete()
    for lang_entry in languages:
        db.add(
            MeetingInterpretation(
                meeting_id=meeting_pk,
                interpreter_email=lang_entry.email,
                languages_json=json.dumps([lang_entry.languageA, lang_entry.languageB]),
                is_sign_language=0,
            )
        )
    for sign_entry in signs:
        db.add(
            MeetingInterpretation(
                meeting_id=meeting_pk,
                interpreter_email=sign_entry.email,
                languages_json=json.dumps([sign_entry.language]),
                is_sign_language=1,
            )
        )


def _to_read(
    meeting: Meeting,
    invitees: list[MeetingInvitee],
    color_map: dict[str, str],
    language_interpreters: list[LanguageInterpreter] | None = None,
    sign_language_channels: list[SignLanguageChannel] | None = None,
) -> MeetingRead:
    date, time, ampm = _split_start(meeting.start_time)
    return MeetingRead(
        id=meeting.meeting_id,
        topic=meeting.topic,
        description=meeting.description or "",
        date=date,
        time=time,
        ampm=ampm,  # type: ignore[arg-type]
        durationMinutes=meeting.duration_minutes,
        timeZone=meeting.time_zone or "",
        passcode=meeting.passcode or "",
        waitingRoom=bool(meeting.waiting_room),
        invitees=[_resolve_invitee_ref(i, color_map) for i in invitees],
        hostVideo="on" if meeting.host_video_on else "off",
        participantVideo="on" if meeting.participant_video_on else "off",
        allowNotes=bool(meeting.my_notes_share),
        continuousChat=bool(meeting.meeting_chat_continuous),
        recurring=bool(meeting.is_recurring),
        recurrence=_parse_recurrence(meeting.recurrence_rule),
        audioOption=meeting.audio_options if meeting.audio_options in ("telephone", "computerAudio", "both") else "both",  # type: ignore[arg-type]
        encryption=meeting.encryption if meeting.encryption in ("enhanced", "e2e") else "enhanced",  # type: ignore[arg-type]
        joinBeforeHost=bool(meeting.join_before_host),
        muteUponEntry=bool(meeting.mute_upon_entry),
        autoRecording=meeting.auto_recording != "none",
        autoRecordingTarget="cloud" if meeting.auto_recording == "cloud" else "local",
        regionBlock=bool(meeting.region_block),
        regionBlockMode=meeting.region_block_mode if meeting.region_block_mode in ("allow", "block") else "block",  # type: ignore[arg-type]
        regionBlockCountries=_parse_country_codes(meeting.region_block_countries),
        alternativeHosts=meeting.alternative_hosts or "",
        enableLanguageInterpretation=bool(meeting.enable_language_interpretation),
        signLanguageInterpretation=bool(meeting.sign_language_interpretation),
        languageInterpreters=language_interpreters or [],
        signLanguageChannels=sign_language_channels or [],
        registrationRequired=bool(meeting.registration_required),
        deletedAt=meeting.deleted_at.isoformat() if meeting.deleted_at else None,
    )


def _load_invitees(db: Session, meeting_pk: int) -> list[MeetingInvitee]:
    return list(
        db.execute(
            select(MeetingInvitee)
            .where(MeetingInvitee.meeting_id == meeting_pk)
            .order_by(MeetingInvitee.id)
        ).scalars()
    )


def _load_invitees_for_meetings(
    db: Session, meeting_pks: list[int]
) -> dict[int, list[MeetingInvitee]]:
    """Single query loading all invitees for the given meeting ids."""
    if not meeting_pks:
        return {}
    rows = list(
        db.execute(
            select(MeetingInvitee)
            .where(MeetingInvitee.meeting_id.in_(meeting_pks))
            .order_by(MeetingInvitee.meeting_id, MeetingInvitee.id)
        ).scalars()
    )
    grouped: dict[int, list[MeetingInvitee]] = {pk: [] for pk in meeting_pks}
    for row in rows:
        grouped.setdefault(row.meeting_id, []).append(row)
    return grouped


def _read_single(db: Session, meeting: Meeting) -> MeetingRead:
    """Helper for endpoints that read one meeting."""
    invitees = _load_invitees(db, meeting.id)
    color_map = _build_color_map(db, [i.email or "" for i in invitees])
    languages, signs = _load_interpreters(db, meeting.id)
    return _to_read(meeting, invitees, color_map, languages, signs)


def _replace_invitees(
    db: Session, meeting_pk: int, refs: list[InviteeRef]
) -> None:
    """Drop existing invitees and re-create from the supplied references.

    Email format is enforced at the schema layer (InviteeRef.email validator),
    so by the time refs reach this function every email is well-formed and
    already lowercased — we just need to dedupe by email.
    """
    db.query(MeetingInvitee).filter(MeetingInvitee.meeting_id == meeting_pk).delete()
    seen: set[str] = set()
    for ref in refs:
        email = ref.email
        if email in seen:
            continue
        seen.add(email)
        db.add(MeetingInvitee(meeting_id=meeting_pk, email=email, name=ref.name))


def list_meetings(db: Session, host_id: int) -> list[MeetingRead]:
    rows = list(
        db.execute(
            select(Meeting)
            .where(Meeting.host_id == host_id, Meeting.deleted_at.is_(None))
            .order_by(Meeting.start_time.asc())
        ).scalars()
    )
    if not rows:
        return []
    invitees_by_meeting = _load_invitees_for_meetings(db, [m.id for m in rows])
    pooled_emails = [
        i.email or "" for invitees in invitees_by_meeting.values() for i in invitees
    ]
    color_map = _build_color_map(db, pooled_emails)
    return [
        _to_read(m, invitees_by_meeting.get(m.id, []), color_map) for m in rows
    ]


def _meeting_ref_match(ref: str) -> ColumnElement[bool]:
    """Match a meeting by its Zoom `meeting_id` string OR its numeric primary
    key. Task harness URLs (e.g. `/meeting/52`) carry the PK, while the app's
    own links use the 11-digit `meeting_id`. The two never collide since
    `meeting_id` values are always 11 digits."""
    conds = [Meeting.meeting_id == ref]
    if ref.isdigit():
        conds.append(Meeting.id == int(ref))
    return or_(*conds)


def get_meeting(db: Session, meeting_id: str, host_id: int) -> MeetingRead | None:
    row = db.execute(
        select(Meeting).where(
            _meeting_ref_match(meeting_id),
            Meeting.host_id == host_id,
            Meeting.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if row is None:
        return None
    return _read_single(db, row)


def create_meeting(db: Session, payload: MeetingCreate, host_id: int) -> MeetingRead:
    meeting_id = (payload.id or "").strip() or _generate_meeting_id()
    start_dt = _require_start(payload.date, payload.time, payload.ampm)

    conflict = db.execute(
        select(Meeting).where(Meeting.meeting_id == meeting_id)
    ).scalar_one_or_none()
    if conflict is not None:
        raise HTTPException(status_code=409, detail="Meeting ID already in use")

    recurrence_payload = payload.recurrence if payload.recurring else None
    meeting = Meeting(
        meeting_id=meeting_id,
        host_id=host_id,
        original_host_id=host_id,
        topic=payload.topic,
        description=payload.description or None,
        type="scheduled",
        status="waiting",
        start_time=start_dt,
        duration_minutes=payload.durationMinutes,
        time_zone=payload.timeZone,
        passcode=payload.passcode or None,
        waiting_room=1 if payload.waitingRoom else 0,
        join_url=f"/j/{meeting_id}",
        invite_link=(
            f"/j/{meeting_id}"
            + (f"?pwd={payload.passcode}" if payload.passcode else "")
        ),
        host_video_on=1 if payload.hostVideo == "on" else 0,
        participant_video_on=1 if payload.participantVideo == "on" else 0,
        my_notes_share=1 if payload.allowNotes else 0,
        meeting_chat_continuous=1 if payload.continuousChat else 0,
        is_recurring=1 if payload.recurring else 0,
        recurrence_rule=_serialize_recurrence(recurrence_payload),
        audio_options=payload.audioOption,
        encryption=payload.encryption,
        join_before_host=1 if payload.joinBeforeHost else 0,
        mute_upon_entry=1 if payload.muteUponEntry else 0,
        auto_recording=payload.autoRecordingTarget if payload.autoRecording else "none",
        region_block="blocked" if payload.regionBlock else None,
        region_block_mode=payload.regionBlockMode,
        region_block_countries=_serialize_country_codes(payload.regionBlockCountries),
        alternative_hosts=payload.alternativeHosts or None,
        enable_language_interpretation=1 if payload.enableLanguageInterpretation else 0,
        sign_language_interpretation=1 if payload.signLanguageInterpretation else 0,
        registration_required=1 if payload.registrationRequired else 0,
    )
    db.add(meeting)
    db.flush()  # populate meeting.id
    _replace_invitees(db, meeting.id, payload.invitees)
    _replace_interpreters(
        db, meeting.id, payload.languageInterpreters, payload.signLanguageChannels
    )
    db.commit()
    db.refresh(meeting)
    return _read_single(db, meeting)


def update_meeting(
    db: Session, meeting_id: str, payload: MeetingUpdate, host_id: int
) -> MeetingRead | None:
    meeting = db.execute(
        select(Meeting).where(
            _meeting_ref_match(meeting_id),
            Meeting.host_id == host_id,
            Meeting.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if meeting is None:
        return None
    start_dt = _require_start(payload.date, payload.time, payload.ampm)
    meeting.topic = payload.topic
    meeting.description = payload.description or None
    meeting.start_time = start_dt
    meeting.duration_minutes = payload.durationMinutes
    meeting.time_zone = payload.timeZone
    meeting.passcode = payload.passcode or None
    meeting.waiting_room = 1 if payload.waitingRoom else 0
    meeting.host_video_on = 1 if payload.hostVideo == "on" else 0
    meeting.participant_video_on = 1 if payload.participantVideo == "on" else 0
    meeting.my_notes_share = 1 if payload.allowNotes else 0
    meeting.meeting_chat_continuous = 1 if payload.continuousChat else 0
    meeting.is_recurring = 1 if payload.recurring else 0
    meeting.recurrence_rule = _serialize_recurrence(
        payload.recurrence if payload.recurring else None
    )
    meeting.audio_options = payload.audioOption
    meeting.encryption = payload.encryption
    meeting.join_before_host = 1 if payload.joinBeforeHost else 0
    meeting.mute_upon_entry = 1 if payload.muteUponEntry else 0
    meeting.auto_recording = payload.autoRecordingTarget if payload.autoRecording else "none"
    meeting.region_block = "blocked" if payload.regionBlock else None
    meeting.region_block_mode = payload.regionBlockMode
    meeting.region_block_countries = _serialize_country_codes(payload.regionBlockCountries)
    meeting.alternative_hosts = payload.alternativeHosts or None
    meeting.enable_language_interpretation = 1 if payload.enableLanguageInterpretation else 0
    meeting.sign_language_interpretation = 1 if payload.signLanguageInterpretation else 0
    meeting.registration_required = 1 if payload.registrationRequired else 0
    if payload.passcode:
        meeting.invite_link = f"/j/{meeting_id}?pwd={payload.passcode}"
    else:
        meeting.invite_link = f"/j/{meeting_id}"
    _replace_invitees(db, meeting.id, payload.invitees)
    _replace_interpreters(
        db, meeting.id, payload.languageInterpreters, payload.signLanguageChannels
    )
    db.commit()
    db.refresh(meeting)
    return _read_single(db, meeting)


def delete_meeting(db: Session, meeting_id: str, host_id: int) -> bool:
    """Soft delete — moves the meeting to the trashcan."""
    meeting = db.execute(
        select(Meeting).where(
            Meeting.meeting_id == meeting_id,
            Meeting.host_id == host_id,
            Meeting.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if meeting is None:
        return False
    meeting.deleted_at = datetime.utcnow()
    db.commit()
    return True


def list_trashed_meetings(db: Session, host_id: int) -> list[MeetingRead]:
    rows = list(
        db.execute(
            select(Meeting)
            .where(Meeting.host_id == host_id, Meeting.deleted_at.is_not(None))
            .order_by(Meeting.deleted_at.desc())
        ).scalars()
    )
    if not rows:
        return []
    invitees_by_meeting = _load_invitees_for_meetings(db, [m.id for m in rows])
    pooled_emails = [
        i.email or "" for invitees in invitees_by_meeting.values() for i in invitees
    ]
    color_map = _build_color_map(db, pooled_emails)
    return [
        _to_read(m, invitees_by_meeting.get(m.id, []), color_map) for m in rows
    ]


def recover_meeting(db: Session, meeting_id: str, host_id: int) -> MeetingRead | None:
    meeting = db.execute(
        select(Meeting).where(
            Meeting.meeting_id == meeting_id,
            Meeting.host_id == host_id,
            Meeting.deleted_at.is_not(None),
        )
    ).scalar_one_or_none()
    if meeting is None:
        return None
    meeting.deleted_at = None
    db.commit()
    db.refresh(meeting)
    return _read_single(db, meeting)


def permanently_delete_meeting(db: Session, meeting_id: str, host_id: int) -> bool:
    meeting = db.execute(
        select(Meeting).where(
            Meeting.meeting_id == meeting_id,
            Meeting.host_id == host_id,
            Meeting.deleted_at.is_not(None),
        )
    ).scalar_one_or_none()
    if meeting is None:
        return False
    db.delete(meeting)
    db.commit()
    return True


def permanently_delete_all_trashed(db: Session, host_id: int) -> int:
    rows = list(
        db.execute(
            select(Meeting).where(
                Meeting.host_id == host_id,
                Meeting.deleted_at.is_not(None),
            )
        ).scalars()
    )
    for row in rows:
        db.delete(row)
    db.commit()
    return len(rows)


def _generate_passcode() -> str:
    return "".join(str(random.randint(0, 9)) for _ in range(6))


def _participant_to_read(p: MeetingParticipant) -> ParticipantRead:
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


def create_instant_meeting(db: Session, host_id: int) -> InstantMeetingResponse:
    """Spin up a started meeting for the current host immediately."""
    meeting_id = _generate_meeting_id()
    while db.execute(
        select(Meeting).where(Meeting.meeting_id == meeting_id)
    ).scalar_one_or_none() is not None:
        meeting_id = _generate_meeting_id()

    user = db.execute(select(User).where(User.id == host_id)).scalar_one_or_none()
    host_name = (user.first_name if user else None) or (user.email if user else None) or "Host"
    passcode = _generate_passcode()
    join_url = f"/j/{meeting_id}?pwd={passcode}"

    meeting = Meeting(
        meeting_id=meeting_id,
        host_id=host_id,
        original_host_id=host_id,
        topic=f"{host_name}'s Personal Meeting Room",
        type="instant",
        status="started",
        start_time=datetime.utcnow(),
        duration_minutes=0,
        time_zone=None,
        passcode=passcode,
        join_url=join_url,
        invite_link=join_url,
    )
    db.add(meeting)
    db.flush()

    now = datetime.utcnow()
    pick_count = len(_FAKE_STATE_PATTERN)
    # Deterministic ordering — the same fake participants join (in the same
    # order) every time the host starts an instant meeting, instead of a fresh
    # random sample on each click.
    fake_users: list[User] = list(
        db.execute(
            select(User)
            .where(User.id != host_id)
            .where(User.deleted_at.is_(None))
            .order_by(User.id)
            .limit(pick_count)
        ).scalars()
    )

    fake_participants: list[MeetingParticipant] = []
    for fake_user, (mic_on, video_on) in zip(fake_users, _FAKE_STATE_PATTERN):
        p = MeetingParticipant(
            meeting_id=meeting.id,
            user_id=fake_user.id,
            display_name=fake_user.display_name,
            email=fake_user.email,
            join_time=now,
            leave_time=None,
            role="attendee",
            status="in_meeting",
            mic_on=mic_on,
            video_on=video_on,
        )
        db.add(p)
        fake_participants.append(p)
    db.flush()

    if fake_participants:
        created: list[MeetingMessage] = []
        total = len(_FAKE_MESSAGES)
        for idx, fm in enumerate(_FAKE_MESSAGES):
            participant = fake_participants[fm.participant_idx % len(fake_participants)]
            parent_id = (
                created[fm.parent_idx].id if fm.parent_idx is not None else None
            )
            sent = now - timedelta(seconds=(total - idx) * 30)
            msg = MeetingMessage(
                meeting_id=meeting.id,
                sender_participant_id=participant.id,
                sender_name=participant.display_name,
                recipient="Everyone",
                body=fm.body,
                sent_at=sent,
                created_at=sent,
                parent_id=parent_id,
            )
            db.add(msg)
            db.flush()
            created.append(msg)

    db.commit()
    db.refresh(meeting)

    return InstantMeetingResponse(
        meeting_id=meeting_id,
        passcode=passcode,
        host_url=f"/wc/{meeting_id}/start",
        join_url=join_url,
        topic=meeting.topic,
    )


def _resolve_meeting_pk(db: Session, meeting_id: str) -> Meeting:
    meeting = db.execute(
        select(Meeting).where(
            Meeting.meeting_id == meeting_id,
            Meeting.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if meeting is None:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return meeting


def _seed_invitees_as_participants(db: Session, meeting: Meeting) -> None:
    """For scheduled meetings, mint a `MeetingParticipant` row for every invitee on the
    host's first join so the meeting room shows the actual invitee list (mirroring the
    instant-meeting fake-participant pattern, but driven by invitees rather than random
    users). Re-entering an in-progress meeting is a no-op — the caller checks first."""
    invitees = _load_invitees(db, meeting.id)
    if not invitees:
        return

    emails = [(i.email or "").lower() for i in invitees if i.email]
    users_by_email: dict[str, User] = {}
    if emails:
        rows = db.execute(select(User).where(User.email.in_(emails))).scalars()
        users_by_email = {u.email.lower(): u for u in rows if u.email}

    # Load already-existing participant user_ids to guard against double-seeding
    # (e.g. two tabs opening the same meeting simultaneously).
    existing_user_ids: set[int] = set(
        db.execute(
            select(MeetingParticipant.user_id).where(
                MeetingParticipant.meeting_id == meeting.id,
                MeetingParticipant.user_id.isnot(None),
            )
        ).scalars()
    )
    existing_emails: set[str] = set(
        (e or "").lower()
        for e in db.execute(
            select(MeetingParticipant.email).where(
                MeetingParticipant.meeting_id == meeting.id,
                MeetingParticipant.user_id.is_(None),
            )
        ).scalars()
    )

    now = datetime.utcnow()
    fake_participants: list[MeetingParticipant] = []
    for idx, invitee in enumerate(invitees):
        matched = users_by_email.get((invitee.email or "").lower())
        # Skip if already seeded
        if matched is not None and matched.id in existing_user_ids:
            continue
        if matched is None and (invitee.email or "").lower() in existing_emails:
            continue
        display_name = (
            (matched.display_name if matched else None)
            or (matched.first_name if matched else None)
            or invitee.name
            or invitee.email
            or "Guest"
        )
        mic_on, video_on = _FAKE_STATE_PATTERN[idx % len(_FAKE_STATE_PATTERN)]
        p = MeetingParticipant(
            meeting_id=meeting.id,
            user_id=matched.id if matched else None,
            display_name=display_name,
            email=invitee.email,
            join_time=now,
            leave_time=None,
            role="attendee",
            status="in_meeting",
            mic_on=mic_on,
            video_on=video_on,
        )
        db.add(p)
        fake_participants.append(p)
    db.flush()

    if fake_participants:
        created: list[MeetingMessage] = []
        total = len(_FAKE_MESSAGES)
        for idx_msg, fm in enumerate(_FAKE_MESSAGES):
            participant = fake_participants[fm.participant_idx % len(fake_participants)]
            parent_id = (
                created[fm.parent_idx].id if fm.parent_idx is not None else None
            )
            sent = now - timedelta(seconds=(total - idx_msg) * 30)
            msg = MeetingMessage(
                meeting_id=meeting.id,
                sender_participant_id=participant.id,
                sender_name=participant.display_name,
                recipient="Everyone",
                body=fm.body,
                sent_at=sent,
                created_at=sent,
                parent_id=parent_id,
            )
            db.add(msg)
            db.flush()
            created.append(msg)


def _reconcile_invitees_with_participants(db: Session, meeting: Meeting) -> None:
    """Sync participant rows with the current meeting_invitees list.

    Called when the host re-joins a meeting that's already 'started' so that
    edits to the invitee list (removals and additions) are reflected in the room:
    - Participants for removed invitees are set to 'left'.
    - Participants for re-added invitees are restored to 'in_meeting'.
    - Newly-added invitees with no participant row yet are seeded.
    """
    invitees = _load_invitees(db, meeting.id)
    now = datetime.utcnow()

    emails = [(i.email or "").lower() for i in invitees if i.email]
    users_by_email: dict[str, User] = {}
    if emails:
        rows = db.execute(select(User).where(User.email.in_(emails))).scalars()
        users_by_email = {u.email.lower(): u for u in rows if u.email}

    current_user_ids: set[int] = {u.id for u in users_by_email.values()}
    current_emails: set[str] = set(emails)

    # Load all non-host participant rows
    all_non_host: list[MeetingParticipant] = list(
        db.execute(
            select(MeetingParticipant).where(
                MeetingParticipant.meeting_id == meeting.id,
                MeetingParticipant.user_id != meeting.host_id,
            )
        ).scalars()
    )

    by_user_id: dict[int, MeetingParticipant] = {
        p.user_id: p for p in all_non_host if p.user_id is not None
    }
    by_email: dict[str, MeetingParticipant] = {
        (p.email or "").lower(): p
        for p in all_non_host
        if p.user_id is None and p.email
    }

    # Step 1 — mark participants for removed invitees as 'left'
    for p in all_non_host:
        if p.status == "removed":
            continue  # Host explicitly removed them; preserve that state
        is_current = (
            p.user_id in current_user_ids
            if p.user_id is not None
            else (p.email or "").lower() in current_emails
        )
        if not is_current:
            p.status = "left"
            p.leave_time = now

    # Step 2 — ensure every current invitee has an active participant row
    new_participants: list[MeetingParticipant] = []
    for idx, invitee in enumerate(invitees):
        matched = users_by_email.get((invitee.email or "").lower())
        existing_p = (
            by_user_id.get(matched.id)
            if matched is not None
            else by_email.get((invitee.email or "").lower())
        )
        if existing_p is not None:
            if existing_p.status == "left":
                existing_p.status = "in_meeting"
                existing_p.leave_time = None
                existing_p.join_time = now
            continue
        display_name = (
            (matched.display_name if matched else None)
            or (matched.first_name if matched else None)
            or invitee.name
            or invitee.email
            or "Guest"
        )
        mic_on, video_on = _FAKE_STATE_PATTERN[idx % len(_FAKE_STATE_PATTERN)]
        new_participants.append(
            MeetingParticipant(
                meeting_id=meeting.id,
                user_id=matched.id if matched else None,
                display_name=display_name,
                email=invitee.email,
                join_time=now,
                leave_time=None,
                role="attendee",
                status="in_meeting",
                mic_on=mic_on,
                video_on=video_on,
            )
        )
    for p in new_participants:
        db.add(p)
    if new_participants:
        db.flush()


def join_meeting(db: Session, meeting_id: str, user_id: int) -> ParticipantRead:
    meeting = _resolve_meeting_pk(db, meeting_id)
    # Non-hosts cannot join an ended meeting; the host can re-open it.
    if meeting.status == "ended" and meeting.host_id != user_id:
        raise HTTPException(status_code=410, detail="Meeting has ended")
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()

    # For non-instant meetings, only the host or an invitee may join.
    # Match by email — user_id is not guaranteed to be set on MeetingInvitee rows
    # created via the API (_replace_invitees only stores email/name).
    if meeting.type != "instant" and meeting.host_id != user_id:
        user_email = (user.email or "").lower() if user else ""
        invitee = (
            db.execute(
                select(MeetingInvitee).where(
                    MeetingInvitee.meeting_id == meeting.id,
                    func.lower(MeetingInvitee.email) == user_email,
                )
            ).scalar_one_or_none()
            if user_email
            else None
        )
        if invitee is None:
            raise HTTPException(status_code=403, detail="You are not invited to this meeting")

    participant = _participant_for_user(db, meeting.id, user_id)
    if (
        meeting.host_tools_lock_meeting
        and not _can_manage_host_tools(meeting, user_id, participant)
    ):
        raise HTTPException(status_code=403, detail="Meeting is locked")

    # Scheduled-meeting first-join: atomically claim the seed right by flipping
    # meeting status waiting→started. Only the first concurrent request wins
    # (rowcount > 0); later ones skip the seed and find pre-existing rows.
    # This serializes concurrent joins at the DB level, preventing the duplicate
    # seeding that occurs when two requests both see existing=0 before either commits.
    if meeting.type != "instant" and meeting.host_id == user_id:
        result = db.execute(
            update(Meeting)
            .where(
                Meeting.id == meeting.id,
                ~Meeting.status.in_(["started", "ended"]),
            )
            .values(status="started")
        )
        if result.rowcount > 0:
            meeting.status = "started"
            _seed_invitees_as_participants(db, meeting)
        else:
            # Meeting was already started or ended — reconcile participants with
            # the current invitee list. If ended, promote back to started so the
            # host can re-run the session (all old participants are already 'left').
            meeting.status = "started"
            _reconcile_invitees_with_participants(db, meeting)
    display_name = (
        (user.display_name if user else None)
        or (user.first_name if user else None)
        or (user.email if user else None)
        or "Guest"
    )

    now = datetime.utcnow()
    incoming_role = "host" if meeting.host_id == user_id else "attendee"
    if participant is None:
        participant = MeetingParticipant(
            meeting_id=meeting.id,
            user_id=user_id,
            display_name=display_name,
            email=user.email if user else None,
            join_time=now,
            leave_time=None,
            role=incoming_role,
            status="in_meeting",
            mic_on=0,
            video_on=0,
        )
        db.add(participant)
    else:
        if participant.status == "removed":
            raise HTTPException(
                status_code=403, detail="You have been removed from this meeting"
            )
        participant.join_time = now
        participant.leave_time = None
        participant.status = "in_meeting"
        participant.mic_on = 0
        participant.video_on = 0
        # Preserve elevated co-host role on reconnect; only host promotion overrides.
        if incoming_role == "host" or participant.role != "co-host":
            participant.role = incoming_role
        participant.display_name = display_name

    if meeting.status not in ("started", "ended"):
        meeting.status = "started"

    db.commit()
    db.refresh(participant)
    return _participant_to_read(participant)


def update_participant_state(
    db: Session,
    meeting_id: str,
    user_id: int,
    mic_on: bool | None,
    video_on: bool | None,
    pinned: bool | None = None,
    display_name: str | None = None,
) -> ParticipantRead:
    meeting = _resolve_meeting_pk(db, meeting_id)
    participant = db.execute(
        select(MeetingParticipant).where(
            MeetingParticipant.meeting_id == meeting.id,
            MeetingParticipant.user_id == user_id,
        )
    ).scalar_one_or_none()
    if participant is None:
        raise HTTPException(status_code=404, detail="Participant not found")
    if participant.status != "in_meeting":
        raise HTTPException(
            status_code=403, detail="Participant is not active in this meeting"
        )
    privileged = _can_manage_host_tools(meeting, user_id, participant)

    if (
        display_name is not None
        and not privileged
        and not meeting.host_tools_allow_rename
    ):
        raise HTTPException(status_code=403, detail="Rename is disabled by the host")
    if mic_on is True and not privileged and not meeting.host_tools_allow_unmute:
        raise HTTPException(status_code=403, detail="Unmute is disabled by the host")
    if video_on is True and not privileged and not meeting.host_tools_allow_start_video:
        raise HTTPException(
            status_code=403, detail="Starting video is disabled by the host"
        )

    if mic_on is not None:
        participant.mic_on = 1 if mic_on else 0
    if video_on is not None:
        participant.video_on = 1 if video_on else 0
    if pinned is not None:
        participant.pinned = 1 if pinned else 0
    if display_name is not None:
        next_name = display_name.strip()
        if not next_name:
            raise HTTPException(status_code=400, detail="Display name cannot be empty")
        if len(next_name) > 255:
            raise HTTPException(status_code=400, detail="Display name too long")
        participant.display_name = next_name

    db.commit()
    db.refresh(participant)
    return _participant_to_read(participant)


def list_participants(db: Session, meeting_id: str) -> list[ParticipantRead]:
    meeting = _resolve_meeting_pk(db, meeting_id)
    rows = list(
        db.execute(
            select(MeetingParticipant)
            .where(MeetingParticipant.meeting_id == meeting.id)
            .order_by(MeetingParticipant.id.asc())
        ).scalars()
    )
    return [_participant_to_read(p) for p in rows]


def _message_to_read(m: MeetingMessage) -> MessageRead:
    return MessageRead(
        id=m.id,
        meeting_id=m.meeting_id,
        sender_participant_id=m.sender_participant_id,
        sender_name=m.sender_name,
        recipient=m.recipient,
        body="" if m.deleted_at is not None else m.body,
        sent_at=m.sent_at.isoformat(),
        parent_id=m.parent_id,
        edited_at=m.edited_at.isoformat() if m.edited_at else None,
        deleted_at=m.deleted_at.isoformat() if m.deleted_at else None,
    )


def list_messages(db: Session, meeting_id: str) -> list[MessageRead]:
    meeting = _resolve_meeting_pk(db, meeting_id)
    rows = list(
        db.execute(
            select(MeetingMessage)
            .where(MeetingMessage.meeting_id == meeting.id)
            .order_by(MeetingMessage.sent_at.asc(), MeetingMessage.id.asc())
        ).scalars()
    )
    return [_message_to_read(m) for m in rows]


def create_message(
    db: Session,
    meeting_id: str,
    user_id: int,
    body: str,
    recipient: str = "Everyone",
    parent_id: int | None = None,
) -> MessageRead:
    meeting = _resolve_meeting_pk(db, meeting_id)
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
    if not _can_manage_host_tools(meeting, user_id, sender) and not meeting.host_tools_allow_chat:
        raise HTTPException(status_code=403, detail="Chat is disabled by the host")

    if parent_id is not None:
        parent = db.execute(
            select(MeetingMessage).where(
                MeetingMessage.id == parent_id,
                MeetingMessage.meeting_id == meeting.id,
            )
        ).scalar_one_or_none()
        if parent is None:
            raise HTTPException(status_code=404, detail="Parent message not found")

    now = datetime.utcnow()
    msg = MeetingMessage(
        meeting_id=meeting.id,
        sender_participant_id=sender.id,
        sender_name=sender.display_name,
        recipient=recipient,
        body=body,
        sent_at=now,
        created_at=now,
        parent_id=parent_id,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return _message_to_read(msg)


def update_message(
    db: Session,
    meeting_id: str,
    message_id: int,
    user_id: int,
    body: str,
) -> MessageRead:
    meeting = _resolve_meeting_pk(db, meeting_id)
    msg = db.execute(
        select(MeetingMessage).where(
            MeetingMessage.id == message_id,
            MeetingMessage.meeting_id == meeting.id,
        )
    ).scalar_one_or_none()
    if msg is None or msg.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Message not found")
    msg.body = body
    msg.edited_at = datetime.utcnow()
    db.commit()
    db.refresh(msg)
    return _message_to_read(msg)


def delete_message(
    db: Session,
    meeting_id: str,
    message_id: int,
    user_id: int,
) -> MessageRead:
    meeting = _resolve_meeting_pk(db, meeting_id)
    msg = db.execute(
        select(MeetingMessage).where(
            MeetingMessage.id == message_id,
            MeetingMessage.meeting_id == meeting.id,
        )
    ).scalar_one_or_none()
    if msg is None:
        raise HTTPException(status_code=404, detail="Message not found")
    msg.deleted_at = datetime.utcnow()
    db.commit()
    db.refresh(msg)
    return _message_to_read(msg)


def _get_participant(
    db: Session, meeting_pk: int, participant_id: int
) -> MeetingParticipant:
    p = db.execute(
        select(MeetingParticipant).where(
            MeetingParticipant.id == participant_id,
            MeetingParticipant.meeting_id == meeting_pk,
        )
    ).scalar_one_or_none()
    if p is None:
        raise HTTPException(status_code=404, detail="Participant not found")
    return p


def get_meeting_host_state(db: Session, meeting_id: str) -> dict[str, int | None]:
    meeting = _resolve_meeting_pk(db, meeting_id)
    return {
        "host_id": meeting.host_id,
        "original_host_id": meeting.original_host_id or meeting.host_id,
    }


def reclaim_host(
    db: Session, meeting_id: str, user_id: int
) -> list[ParticipantRead]:
    """Original host of the meeting takes the host role back."""
    meeting = _resolve_meeting_pk(db, meeting_id)
    if meeting.original_host_id is None or meeting.original_host_id != user_id:
        raise HTTPException(
            status_code=403, detail="Only the original host can reclaim host"
        )
    if meeting.host_id == user_id:
        raise HTTPException(status_code=400, detail="You are already the host")

    current_host_row = db.execute(
        select(MeetingParticipant).where(
            MeetingParticipant.meeting_id == meeting.id,
            MeetingParticipant.user_id == meeting.host_id,
        )
    ).scalar_one_or_none()
    new_host_row = db.execute(
        select(MeetingParticipant).where(
            MeetingParticipant.meeting_id == meeting.id,
            MeetingParticipant.user_id == user_id,
        )
    ).scalar_one_or_none()
    if new_host_row is None:
        raise HTTPException(status_code=404, detail="Original host is not in the meeting")

    if current_host_row is not None:
        current_host_row.role = "attendee"
    new_host_row.role = "host"
    meeting.host_id = user_id
    db.commit()

    rows = list(
        db.execute(
            select(MeetingParticipant)
            .where(MeetingParticipant.meeting_id == meeting.id)
            .order_by(MeetingParticipant.id.asc())
        ).scalars()
    )
    return [_participant_to_read(p) for p in rows]


def transfer_host_to_participant(
    db: Session, meeting_id: str, host_id: int, participant_id: int
) -> list[ParticipantRead]:
    """Host transfers host role to another participant; current host becomes attendee."""
    meeting = _resolve_meeting_pk(db, meeting_id)
    if meeting.host_id != host_id:
        raise HTTPException(status_code=403, detail="Only the host can transfer host")
    target = _get_participant(db, meeting.id, participant_id)
    if target.user_id == host_id:
        raise HTTPException(status_code=400, detail="Already host")
    if target.user_id is None:
        raise HTTPException(status_code=400, detail="Target participant has no user")
    if target.status != "in_meeting":
        raise HTTPException(
            status_code=400, detail="Target participant is not in the meeting"
        )

    current_host_row = db.execute(
        select(MeetingParticipant).where(
            MeetingParticipant.meeting_id == meeting.id,
            MeetingParticipant.user_id == host_id,
        )
    ).scalar_one_or_none()
    if current_host_row is not None:
        current_host_row.role = "attendee"
    target.role = "host"
    # Pin the current host as the original before we overwrite host_id, so
    # they retain the right to Reclaim Host on legacy meetings that never
    # had original_host_id populated at creation time.
    if meeting.original_host_id is None:
        meeting.original_host_id = host_id
    meeting.host_id = target.user_id

    db.commit()

    rows = list(
        db.execute(
            select(MeetingParticipant)
            .where(MeetingParticipant.meeting_id == meeting.id)
            .order_by(MeetingParticipant.id.asc())
        ).scalars()
    )
    return [_participant_to_read(p) for p in rows]


def make_participant_co_host(
    db: Session, meeting_id: str, host_id: int, participant_id: int
) -> ParticipantRead:
    """Host promotes a participant to co-host."""
    meeting = _resolve_meeting_pk(db, meeting_id)
    if meeting.host_id != host_id:
        raise HTTPException(status_code=403, detail="Only the host can assign co-host")
    target = _get_participant(db, meeting.id, participant_id)
    if target.user_id == host_id:
        raise HTTPException(status_code=400, detail="Cannot assign self as co-host")
    if target.role == "host":
        raise HTTPException(status_code=400, detail="Target is already the host")
    if target.status != "in_meeting":
        raise HTTPException(
            status_code=400, detail="Target participant is not in the meeting"
        )
    target.role = "co-host"
    db.commit()
    db.refresh(target)
    return _participant_to_read(target)


def withdraw_co_host(
    db: Session, meeting_id: str, host_id: int, participant_id: int
) -> ParticipantRead:
    """Host demotes a co-host back to attendee."""
    meeting = _resolve_meeting_pk(db, meeting_id)
    if meeting.host_id != host_id:
        raise HTTPException(status_code=403, detail="Only the host can withdraw co-host")
    target = _get_participant(db, meeting.id, participant_id)
    if target.role != "co-host":
        raise HTTPException(status_code=400, detail="Target is not a co-host")
    target.role = "attendee"
    db.commit()
    db.refresh(target)
    return _participant_to_read(target)


def remove_participant_by_id(
    db: Session, meeting_id: str, host_id: int, participant_id: int
) -> None:
    """Host or co-host removes an attendee from the meeting."""
    meeting = _resolve_meeting_pk(db, meeting_id)
    actor = _participant_for_user(db, meeting.id, host_id)
    if not _can_manage_host_tools(meeting, host_id, actor):
        raise HTTPException(
            status_code=403, detail="Only the host or co-host can remove participants"
        )
    if participant_id == 0:
        raise HTTPException(status_code=400, detail="Invalid participant id")
    participant = db.execute(
        select(MeetingParticipant).where(
            MeetingParticipant.id == participant_id,
            MeetingParticipant.meeting_id == meeting.id,
        )
    ).scalar_one_or_none()
    if participant is None:
        raise HTTPException(status_code=404, detail="Participant not found")
    if participant.user_id == host_id:
        raise HTTPException(status_code=400, detail="Cannot remove yourself")
    if participant.role in ("host", "co-host"):
        raise HTTPException(
            status_code=400, detail="Host and co-host participants cannot be removed"
        )
    if participant.status != "in_meeting":
        raise HTTPException(
            status_code=400, detail="Participant is not in the meeting"
        )

    participant.status = "removed"
    participant.leave_time = datetime.utcnow()
    participant.mic_on = 0
    participant.video_on = 0
    # Soft-removed participants must also drop out of any breakout assignment —
    # the FK cascade only fires on a row delete, and we keep the participant
    # row around for history.
    db.execute(
        delete(BreakoutRoomAssignment).where(
            BreakoutRoomAssignment.participant_id == participant.id
        )
    )
    db.commit()


def set_participant_state_by_id(
    db: Session,
    meeting_id: str,
    host_id: int,
    participant_id: int,
    mic_on: bool | None,
    video_on: bool | None,
    pinned: bool | None = None,
    display_name: str | None = None,
) -> ParticipantRead:
    """Host updates another participant's state by participant id.

    Pin toggles are allowed for non-hosts as well (pinning is a per-viewer
    preference). Mic/video/rename remain host-only.
    """
    meeting = _resolve_meeting_pk(db, meeting_id)
    needs_host_priv = (
        mic_on is not None or video_on is not None or display_name is not None
    )
    if needs_host_priv and meeting.host_id != host_id:
        raise HTTPException(
            status_code=403, detail="Only the host can change other participants"
        )
    participant = db.execute(
        select(MeetingParticipant).where(
            MeetingParticipant.id == participant_id,
            MeetingParticipant.meeting_id == meeting.id,
        )
    ).scalar_one_or_none()
    if participant is None:
        raise HTTPException(status_code=404, detail="Participant not found")
    if participant.status != "in_meeting":
        raise HTTPException(
            status_code=403, detail="Participant is not active in this meeting"
        )

    if mic_on is not None:
        participant.mic_on = 1 if mic_on else 0
    if video_on is not None:
        participant.video_on = 1 if video_on else 0
    if pinned is not None:
        participant.pinned = 1 if pinned else 0
    if display_name is not None:
        next_name = display_name.strip()
        if not next_name:
            raise HTTPException(status_code=400, detail="Display name cannot be empty")
        if len(next_name) > 255:
            raise HTTPException(status_code=400, detail="Display name too long")
        participant.display_name = next_name

    db.commit()
    db.refresh(participant)
    return _participant_to_read(participant)


def mute_all_participants(
    db: Session, meeting_id: str, host_id: int
) -> list[ParticipantRead]:
    """Host mutes everyone — sets mic_on=0 for every in-meeting participant."""
    meeting = _resolve_meeting_pk(db, meeting_id)
    if meeting.host_id != host_id:
        raise HTTPException(status_code=403, detail="Only the host can mute all")

    rows = list(
        db.execute(
            select(MeetingParticipant)
            .where(MeetingParticipant.meeting_id == meeting.id)
            .where(MeetingParticipant.status == "in_meeting")
            .order_by(MeetingParticipant.id.asc())
        ).scalars()
    )
    for p in rows:
        p.mic_on = 0
    db.commit()

    refreshed = list(
        db.execute(
            select(MeetingParticipant)
            .where(MeetingParticipant.meeting_id == meeting.id)
            .order_by(MeetingParticipant.id.asc())
        ).scalars()
    )
    return [_participant_to_read(p) for p in refreshed]


def end_meeting_for_all(db: Session, meeting_id: str, host_id: int) -> None:
    """Host ends the meeting for everyone — marks all participants left and
    flips the meeting to ended."""
    meeting = _resolve_meeting_pk(db, meeting_id)
    if meeting.host_id != host_id:
        raise HTTPException(status_code=403, detail="Only the host can end the meeting")

    now = datetime.utcnow()
    rows = db.execute(
        select(MeetingParticipant).where(
            MeetingParticipant.meeting_id == meeting.id,
            MeetingParticipant.status == "in_meeting",
        )
    ).scalars()
    for p in rows:
        p.leave_time = now
        p.status = "left"
        p.mic_on = 0
        p.video_on = 0

    meeting.status = "ended"
    db.commit()


def leave_meeting(db: Session, meeting_id: str, user_id: int) -> None:
    meeting = _resolve_meeting_pk(db, meeting_id)
    participant = db.execute(
        select(MeetingParticipant).where(
            MeetingParticipant.meeting_id == meeting.id,
            MeetingParticipant.user_id == user_id,
        )
    ).scalar_one_or_none()
    if participant is None:
        return

    participant.leave_time = datetime.utcnow()
    participant.status = "left"
    participant.mic_on = 0
    participant.video_on = 0

    remaining = db.execute(
        select(MeetingParticipant).where(
            MeetingParticipant.meeting_id == meeting.id,
            MeetingParticipant.status == "in_meeting",
            MeetingParticipant.id != participant.id,
        )
    ).first()
    if remaining is None:
        meeting.status = "ended"

    db.commit()
