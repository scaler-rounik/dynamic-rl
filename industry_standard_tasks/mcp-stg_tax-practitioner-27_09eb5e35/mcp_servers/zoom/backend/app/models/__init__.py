"""ORM models for the backend."""

from .audit import AuditLog
from .breakout import BreakoutRoom, BreakoutRoomAssignment, BreakoutSession
from .calendar_integration import CalendarIntegration
from .dbchangelog import DbChangelog
from .home import PromotionalOffer, RecentActivity
from .meeting import (
    Meeting,
    MeetingAlternativeHost,
    MeetingAttachment,
    MeetingInterpretation,
    MeetingInvitee,
    MeetingParticipant,
    MeetingPoll,
    MeetingQA,
    MeetingReaction,
    MeetingRegistrant,
)
from .meeting_template import MeetingAgenda, MeetingAgendaShare, MeetingTemplate
from .mock_env import DummyRlEnvMockTable
from .personal import PersonalContact, PersonalDevice
from .recording import (
    Recording,
    RecordingChatMessage,
    RecordingFile,
    RecordingShare,
)
from .summary import Summary, SummarySection, SummaryShare
from .survey import (
    Survey,
    SurveyChoice,
    SurveyMeetingLink,
    SurveyQuestion,
    SurveyResponse,
    SurveySkipLogic,
)
from .transcript import Transcript, TranscriptShare
from .user import User, UserLicense, UserLinkedAccount, UserSession
from .user_settings import UserSettings
from .workspace import AIDoc, Clip, ClipComment, Note, Task, Whiteboard

__all__ = [
    # Existing scaffolding
    "DbChangelog",
    "DummyRlEnvMockTable",
    # User & account
    "User",
    "UserLinkedAccount",
    "UserLicense",
    "UserSession",
    "UserSettings",
    # Personal
    "PersonalDevice",
    "PersonalContact",
    "CalendarIntegration",
    # Meetings
    "Meeting",
    "MeetingInvitee",
    "MeetingAlternativeHost",
    "MeetingParticipant",
    "MeetingRegistrant",
    "MeetingAttachment",
    "MeetingInterpretation",
    "MeetingPoll",
    "MeetingQA",
    "MeetingReaction",
    "MeetingTemplate",
    "MeetingAgenda",
    "MeetingAgendaShare",
    # Recordings
    "Recording",
    "RecordingFile",
    "RecordingShare",
    "RecordingChatMessage",
    # Transcripts
    "Transcript",
    "TranscriptShare",
    # Summaries
    "Summary",
    "SummarySection",
    "SummaryShare",
    # Surveys
    "Survey",
    "SurveyQuestion",
    "SurveyChoice",
    "SurveySkipLogic",
    "SurveyMeetingLink",
    "SurveyResponse",
    # Workspace
    "Whiteboard",
    "Note",
    "Clip",
    "ClipComment",
    "AIDoc",
    "Task",
    # Home
    "RecentActivity",
    "PromotionalOffer",
    # Audit
    "AuditLog",
    # Breakouts
    "BreakoutSession",
    "BreakoutRoom",
    "BreakoutRoomAssignment",
]
