"""Pydantic schemas for the meetings API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.employee import InviteeRef

OnOff = Literal["on", "off"]
AmPm = Literal["AM", "PM"]
RecurrenceType = Literal["Daily", "Weekly", "Monthly", "No Fixed Time"]
EndType = Literal["noEnd", "byDate", "afterCount"]
EncryptionType = Literal["enhanced", "e2e"]
AudioOption = Literal["telephone", "computerAudio", "both"]
RecordingTarget = Literal["local", "cloud"]
RegionBlockMode = Literal["allow", "block"]


class LanguageInterpreter(BaseModel):
    email: str = ""
    languageA: str = ""
    languageB: str = ""


class SignLanguageChannel(BaseModel):
    email: str = ""
    language: str = ""


class RecurrenceRule(BaseModel):
    type: RecurrenceType
    interval: int = Field(default=1, ge=1)
    endType: EndType = "noEnd"
    endDate: str | None = None
    endAfter: int | None = Field(default=None, ge=1)
    skippedDates: list[str] = Field(default_factory=list)


class MeetingBase(BaseModel):
    """Shared fields between create / update / read."""

    model_config = ConfigDict(populate_by_name=True)

    topic: str
    description: str = ""
    date: str = Field(description="MM/DD/YYYY")
    time: str = Field(description="h:mm (12-hour)")
    ampm: AmPm
    durationMinutes: int = Field(ge=0, le=24 * 60)
    timeZone: str
    passcode: str = ""
    waitingRoom: bool = False
    invitees: list[InviteeRef] = Field(default_factory=list)
    hostVideo: OnOff = "on"
    participantVideo: OnOff = "on"
    allowNotes: bool = True
    continuousChat: bool = True
    recurring: bool = False
    recurrence: RecurrenceRule | None = None
    audioOption: AudioOption = "both"
    encryption: EncryptionType = "enhanced"
    joinBeforeHost: bool = True
    muteUponEntry: bool = False
    autoRecording: bool = False
    autoRecordingTarget: RecordingTarget = "local"
    regionBlock: bool = False
    regionBlockMode: RegionBlockMode = "block"
    regionBlockCountries: list[str] = Field(default_factory=list)
    alternativeHosts: str = ""
    enableLanguageInterpretation: bool = False
    signLanguageInterpretation: bool = False
    languageInterpreters: list[LanguageInterpreter] = Field(default_factory=list)
    signLanguageChannels: list[SignLanguageChannel] = Field(default_factory=list)
    registrationRequired: bool = False


def _validate_recurrence_consistency(instance: "MeetingBase") -> "MeetingBase":
    if instance.recurring and instance.recurrence is None:
        raise ValueError("recurrence is required when recurring is true")
    return instance


class MeetingCreate(MeetingBase):
    """Optional explicit id (e.g. PMI). Server generates one when omitted."""

    id: str | None = None

    _check_recurrence = model_validator(mode="after")(_validate_recurrence_consistency)


class MeetingUpdate(MeetingBase):
    """Update payload — same shape as create, no id (path param carries it)."""

    _check_recurrence = model_validator(mode="after")(_validate_recurrence_consistency)


class MeetingRead(MeetingBase):
    id: str
    deletedAt: str | None = None


class InstantMeetingResponse(BaseModel):
    """Returned when a host starts an instant meeting."""

    meeting_id: str
    passcode: str
    host_url: str
    join_url: str
    topic: str


class MeetingHostState(BaseModel):
    """Live host info for the meeting room."""

    host_id: int
    original_host_id: int | None


class MeetingHostToolsRead(BaseModel):
    """Live Host tools settings for a meeting room."""

    lockMeeting: bool
    waitingRoom: bool
    hideProfilePictures: bool
    allowShareScreen: bool
    allowChat: bool
    allowRenameThemselves: bool
    allowUnmuteThemselves: bool
    allowStartVideo: bool
    allowShareWhiteboards: bool
    allowRequestCloudRecording: bool


class MeetingHostToolsUpdate(BaseModel):
    """Partial update body for live Host tools settings."""

    lockMeeting: bool | None = None
    waitingRoom: bool | None = None
    hideProfilePictures: bool | None = None
    allowShareScreen: bool | None = None
    allowChat: bool | None = None
    allowRenameThemselves: bool | None = None
    allowUnmuteThemselves: bool | None = None
    allowStartVideo: bool | None = None
    allowShareWhiteboards: bool | None = None
    allowRequestCloudRecording: bool | None = None


class ParticipantStateUpdate(BaseModel):
    """Body for PATCH /meetings/{id}/participant/state."""

    mic_on: bool | None = None
    video_on: bool | None = None
    pinned: bool | None = None
    display_name: str | None = Field(default=None, max_length=255)


NvfKind = Literal["yes", "no", "slower", "faster", "coffee", "hand", "brb"]


class ParticipantRead(BaseModel):
    id: int
    meeting_id: int
    user_id: int | None
    display_name: str
    role: str
    status: str
    mic_on: bool
    video_on: bool
    pinned: bool
    nvf_status: NvfKind | None = None
    join_time: str | None
    leave_time: str | None


class NvfStatusUpdate(BaseModel):
    """Body for setting/clearing a participant's NVF status. `kind=null`
    clears it. Sending the same kind that's currently set is treated as a
    toggle-off by the client; the server just stores whatever is sent."""

    kind: NvfKind | None = None


class MessageRead(BaseModel):
    id: int
    meeting_id: int
    sender_participant_id: int | None
    sender_name: str
    recipient: str
    body: str
    sent_at: str
    parent_id: int | None = None
    edited_at: str | None = None
    deleted_at: str | None = None


class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    recipient: str = "Everyone"
    parent_id: int | None = None


class MessageUpdate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class ReactionCreate(BaseModel):
    emoji: str = Field(min_length=1, max_length=16)


class ReactionRead(BaseModel):
    id: int
    meeting_id: int
    participant_id: int | None
    user_id: int | None
    sender_name: str
    emoji: str
    created_at: str
class MeetingTemplateSettings(BaseModel):
    """Subset of a meeting's options captured when saving a template."""

    topic: str | None = None
    description: str | None = None
    duration_minutes: int | None = None
    time_zone: str | None = None
    passcode: str | None = None
    host_video_on: bool | None = None
    participant_video_on: bool | None = None
    my_notes_share: bool | None = None
    meeting_chat_continuous: bool | None = None
    audio_options: str | None = None
    encryption: str | None = None
    join_before_host: bool | None = None
    mute_upon_entry: bool | None = None
    auto_recording: str | None = None
    waiting_room: bool | None = None
    alternative_hosts: str | None = None
    registration_required: bool | None = None


class MeetingTemplateRead(BaseModel):
    id: int
    name: str
    is_system: bool
    created_at: str
    updated_at: str
    settings: MeetingTemplateSettings


class MeetingTemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    meeting_id: str | None = None
