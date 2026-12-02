"""Pydantic schemas for the surveys API.

Field shapes mirror Zoom's wire format 1:1 (camelCase + snake_case mix matches
what their endpoints emit). The list endpoint returns a `contents` array; the
detail endpoint returns the survey wrapped in `result` with `questions` nested.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------- list view


class SurveyListItem(BaseModel):
    """One row in the survey library list view."""

    model_config = ConfigDict(populate_by_name=True)

    surveyId: str
    name: str
    internalName: str
    description: str
    type: int
    status: int
    anonymous: bool
    published: bool
    starred: bool
    questionCount: int
    responseCount: int = 0
    ownerAccountId: str
    ownerId: str
    ownerFirstName: str
    ownerLastName: str
    ownerName: str
    createTime: int
    modifyTime: int
    editTime: int
    createTimeShow: str
    editTimeShow: str
    sharedWithMe: bool = False
    meetingDefaultSurvey: bool = False
    webinarDefaultSurvey: bool = False
    meetingUserDefaultSurvey: bool = False
    webinarUserDefaultSurvey: bool = False


class SurveyListResult(BaseModel):
    total: int
    page: int
    pageSize: int
    contents: list[SurveyListItem]


class SurveyListResponse(BaseModel):
    status: bool = True
    errorCode: int = 0
    errorMessage: Optional[str] = None
    result: SurveyListResult


class SurveyListRequest(BaseModel):
    """Body for POST new_list_survey. Matches Zoom's filter shape."""

    category: int = 2
    starStatus: Optional[int] = None
    status: Optional[int] = None
    # 0 = draft only, 1 = published only, None = no filter. Zoom doesn't expose
    # this field on the wire — it's a clone extension that powers the FE's
    # "Draft" filter chip.
    published: Optional[int] = None
    name: str = ""
    sortColumn: int = 7
    sortAsc: bool = False
    types: list[int] = Field(default_factory=list)
    pageSize: int = 12
    page: int = 1


# ---------------------------------------------------------------- counts / setting


class SelfSurveyCount(BaseModel):
    surveyCount: int
    zccSurveyCount: int = 0
    pollCount: int
    surveyLimit: int = 500
    pollLimit: int = 500
    zccSurveyLimit: int = 1000


class AllTypeCountResult(BaseModel):
    selfSurveyCount: SelfSurveyCount


class AllTypeCountResponse(BaseModel):
    status: bool = True
    errorCode: int = 0
    errorMessage: Optional[str] = None
    result: AllTypeCountResult


class VotedCountResponse(BaseModel):
    status: bool = True
    errorCode: int = 0
    errorMessage: Optional[str] = None
    result: int


class SettingResult(BaseModel):
    """Account-level survey settings stub. Real Zoom payload is much larger;
    we only surface what the builder reads."""

    allowSurveyCreate: bool = True
    allowPollCreate: bool = True
    allowQuizCreate: bool = True


class SettingResponse(BaseModel):
    status: bool = True
    errorCode: int = 0
    errorMessage: Optional[str] = None
    result: SettingResult


# ---------------------------------------------------------------- question detail


class ImageData(BaseModel):
    zoomFileId: str = ""
    ownerType: str = ""
    ownerId: str = ""
    name: str = ""
    size: str = ""
    imageDescription: str = ""


class VoiceData(BaseModel):
    assetId: str = ""


class PossibleAnswer(BaseModel):
    id: str
    value: str
    label: str = ""
    order: int
    weight: float = 0.0


class RightAnswer(BaseModel):
    id: str
    order: int


class QuestionOptions(BaseModel):
    questionSubName: str = ""
    questionTips: str = ""
    required: bool = False
    imageData: ImageData = Field(default_factory=ImageData)
    voiceData: VoiceData = Field(default_factory=VoiceData)
    possibleAnswers: list[PossibleAnswer] = Field(default_factory=list)
    showAsDropdown: bool = False
    addWeightToChoices: bool = False
    supportBO: bool = False
    minCheck: int = 0
    maxCheck: int = 0
    minCharacter: int = 0
    maxCharacter: int = 0
    caseSensitive: bool = False
    rightAnswers: Optional[list[RightAnswer]] = None


class SurveyQuestionRead(BaseModel):
    name: str
    type: int
    order: int
    question_id: str
    survey_id: str
    creator_id: str
    owner_account_id: str
    owner_id: str
    create_time: int
    modify_time: int
    edit_time: int
    question_options: QuestionOptions


# ---------------------------------------------------------------- detail view


class BackgroundColor(BaseModel):
    selectedColor: str = ""
    customizeColors: list[str] = Field(default_factory=list)


class SurveyDetail(BaseModel):
    """Full survey + questions returned by GET get_survey."""

    model_config = ConfigDict(populate_by_name=True)

    surveyId: str
    name: str
    internalName: str
    description: str
    type: int
    status: int
    order: int = 0
    options: int = 0
    anonymous: bool
    numberedQuestions: bool = True
    showQuestionType: bool = False
    feedbackAfterSubmission: str = ""
    published: bool
    starred: bool
    questionCount: int
    hasResponse: bool = False
    fromModule: int = 1
    ownerAccountId: str
    ownerId: str
    ownerName: str
    creatorId: str
    createTime: int
    modifyTime: int
    editTime: int
    backgroundColor: BackgroundColor = Field(default_factory=BackgroundColor)
    mainLanguage: str = "en-US"
    language: str = "en-US"
    languages: list[str] = Field(default_factory=list)
    linkAccessLevel: int = 0
    version: int = 0
    totalParticipant: int = 0
    totalVotedUser: int = 0
    inMeetingVotedUser: int = 0
    qrCodeVotedUser: int = 0
    questions: list[SurveyQuestionRead]
    surveyLink: str = ""
    shortSurveyLink: str = ""
    meetingDefaultSurvey: bool = False
    webinarDefaultSurvey: bool = False
    meetingUserDefaultSurvey: bool = False
    webinarUserDefaultSurvey: bool = False
    accountLockSurvey: bool = False
    enableChooseFromLibrary: bool = False
    beDefaultSurvey: bool = False
    participantRole: int = 0
    enabled4Meeting: bool = True
    sharedWithMe: bool = False
    ownerAccountName: str = ""
    divisionId: str = ""
    hasAutoStartRule: bool = False
    autoStartSeconds: int = 0
    autoEndSeconds: int = 0
    autoShareSeconds: int = 0
    autoStopShareSeconds: int = 0
    available: bool = True
    routingAccountId: str = ""
    publicLinkInstanceId: str = ""
    active: bool = True
    # Per-meeting launch state. Populated only by the meeting list endpoint;
    # epoch milliseconds. Both null = never launched.
    launchedAt: Optional[int] = None
    endedAt: Optional[int] = None


class SurveyDetailResponse(BaseModel):
    status: bool = True
    errorCode: int = 0
    errorMessage: Optional[str] = None
    result: SurveyDetail


# ---------------------------------------------------------------- meeting view


class MeetingBasicInfo(BaseModel):
    topic: str
    meetingNumberF: str
    hostDisplayName: str
    launchTimeF: Optional[str] = None
    accountName: Optional[str] = None


class MeetingPollListResult(BaseModel):
    surveyList: list[SurveyDetail]
    surveyOwnerList: Optional[list[str]] = None
    selfSurveyCount: Optional[SelfSurveyCount] = None
    meetingBasicInfo: MeetingBasicInfo
    count: int
    libraryCount: int
    sharedCount: int = 0
    divisionList: Optional[list[str]] = None


class MeetingPollListResponse(BaseModel):
    status: bool = True
    errorCode: int = 0
    errorMessage: Optional[str] = None
    result: MeetingPollListResult


class MeetingPollHistoryResponse(BaseModel):
    status: bool = True
    errorCode: int = 0
    errorMessage: Optional[str] = None
    result: list[SurveyDetail] = Field(default_factory=list)


class PollLaunchStateResult(BaseModel):
    surveyId: str
    launchedAt: Optional[int] = None
    endedAt: Optional[int] = None


class PollLaunchStateResponse(BaseModel):
    status: bool = True
    errorCode: int = 0
    errorMessage: Optional[str] = None
    result: PollLaunchStateResult


# ---------------------------------------------------------------- participant survey


class ParticipantSurvey(BaseModel):
    """The single survey attached to a meeting (Survey tab)."""

    surveyId: str
    name: str
    questionCount: int
    anonymous: bool
    showInBrowser: bool


class ParticipantSurveyResponse(BaseModel):
    status: bool = True
    errorCode: int = 0
    errorMessage: Optional[str] = None
    result: Optional[ParticipantSurvey] = None


class AttachSurveyRequest(BaseModel):
    surveyId: str


class UpdateMeetingSurveyRequest(BaseModel):
    showInBrowser: bool


# ---------------------------------------------------------------- write path


class SavePossibleAnswer(BaseModel):
    """Choice on the way in. `id` is empty for new choices, populated for edits."""

    model_config = ConfigDict(populate_by_name=True)

    id: str = ""
    value: str
    label: str = ""
    order: int
    weight: float = 0.0


class SaveQuestionOptions(BaseModel):
    questionSubName: str = ""
    questionTips: str = ""
    required: bool = False
    imageData: ImageData = Field(default_factory=ImageData)
    voiceData: VoiceData = Field(default_factory=VoiceData)
    possibleAnswers: list[SavePossibleAnswer] = Field(default_factory=list)
    showAsDropdown: bool = False
    addWeightToChoices: bool = False
    supportBO: bool = False
    minCheck: int = 0
    maxCheck: int = 0
    minCharacter: int = 0
    maxCharacter: int = 0
    caseSensitive: bool = False
    rightAnswers: Optional[list[RightAnswer]] = None


class SaveQuestion(BaseModel):
    """Question on the way in."""

    question_id: str = ""
    name: str
    type: int
    order: int
    survey_id: str = ""
    question_options: SaveQuestionOptions


class SaveSurveyBody(BaseModel):
    """Inner survey object inside the `{survey: ...}` envelope."""

    model_config = ConfigDict(populate_by_name=True)

    surveyId: str = ""
    name: str
    internalName: str = ""
    description: str = ""
    type: int
    status: int = 0
    # 0 = draft, 1 = published. Defaults to published so existing callers
    # (Zoom's wire format doesn't include this) keep their pre-flag behaviour.
    published: int = 1
    anonymous: bool = False
    numberedQuestions: bool = True
    showQuestionType: bool = False
    feedbackAfterSubmission: str = ""
    questions: list[SaveQuestion]
    questionCount: int = 0
    meetingDefaultSurvey: bool = False
    webinarDefaultSurvey: bool = False
    divisionId: str = ""
    # Phase 3 will populate these. Accept them so future builder versions don't
    # 422 on Save.
    backgroundColor: Optional[BackgroundColor] = None
    mainLanguage: str = "en-US"


class SaveSurveyRequest(BaseModel):
    survey: SaveSurveyBody


class SaveSurveyResult(BaseModel):
    surveyId: str


class SaveSurveyResponse(BaseModel):
    status: bool = True
    errorCode: int = 0
    errorMessage: Optional[str] = None
    result: SaveSurveyResult


class SurveyIdRequest(BaseModel):
    surveyId: str


class SurveyIdResultResponse(BaseModel):
    status: bool = True
    errorCode: int = 0
    errorMessage: Optional[str] = None
    result: SaveSurveyResult


class SurveyIdsRequest(BaseModel):
    surveyIds: list[str]
    # Used by batch_delete_survey to also drop response rows. We don't store
    # responses yet so the flag is accepted but ignored.
    deleteResults: Optional[bool] = False


class IdsResult(BaseModel):
    surveyIds: list[str]


class IdsResponse(BaseModel):
    status: bool = True
    errorCode: int = 0
    errorMessage: Optional[str] = None
    result: IdsResult
