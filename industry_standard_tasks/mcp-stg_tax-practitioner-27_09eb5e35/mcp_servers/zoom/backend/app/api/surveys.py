"""HTTP endpoints for the surveys API.

Routes are mounted at `/api/rest/user/survey/...` and `/api/rest/poll/...`
to mirror Zoom's URL surface 1:1 (only the `/api` prefix is added by
`main.py`). The frontend hits these via the Next.js rewrite.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.config import settings
from app.schemas.survey import (
    AllTypeCountResponse,
    AttachSurveyRequest,
    IdsResponse,
    MeetingPollHistoryResponse,
    MeetingPollListResponse,
    ParticipantSurveyResponse,
    PollLaunchStateResponse,
    PollLaunchStateResult,
    SaveSurveyRequest,
    SaveSurveyResponse,
    SettingResponse,
    SurveyDetailResponse,
    SurveyIdRequest,
    SurveyIdResultResponse,
    SurveyIdsRequest,
    SurveyListRequest,
    SurveyListResponse,
    UpdateMeetingSurveyRequest,
    VotedCountResponse,
)
from app.services import survey_service

# /api/rest/user/survey/... — library endpoints
user_router = APIRouter(prefix="/rest/user/survey", tags=["surveys"])

# /api/rest/poll/... — meeting-attached polls
poll_router = APIRouter(prefix="/rest/poll", tags=["surveys"])

# /api/rest/meeting/{id}/survey — participant-survey attach/detach
meeting_router = APIRouter(prefix="/rest/meeting", tags=["surveys"])


@user_router.post("/new_list_survey", response_model=SurveyListResponse)
def new_list_survey(
    payload: SurveyListRequest, db: Session = Depends(get_db)
) -> SurveyListResponse:
    return survey_service.list_surveys(
        db,
        host_id=settings.current_user_id,
        payload=payload,
        category_my=payload.category == 1,
    )


@user_router.get("/all_type_survey_num", response_model=AllTypeCountResponse)
def all_type_survey_num(db: Session = Depends(get_db)) -> AllTypeCountResponse:
    return survey_service.all_type_counts(db, host_id=settings.current_user_id)


@user_router.get("/get_survey_voted_count", response_model=VotedCountResponse)
def get_survey_voted_count(
    surveyId: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
) -> VotedCountResponse:
    return survey_service.voted_count(
        db, host_id=settings.current_user_id, survey_id=surveyId
    )


@user_router.get("/get_survey", response_model=SurveyDetailResponse)
def get_survey(
    surveyId: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
) -> SurveyDetailResponse:
    result = survey_service.get_survey(
        db, host_id=settings.current_user_id, survey_id=surveyId
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Survey not found")
    return result


@user_router.get("/setting", response_model=SettingResponse)
def get_setting() -> SettingResponse:
    return survey_service.get_setting()


@user_router.post("/add_survey", response_model=SaveSurveyResponse)
def add_survey(
    payload: SaveSurveyRequest, db: Session = Depends(get_db)
) -> SaveSurveyResponse:
    return survey_service.add_survey(
        db, host_id=settings.current_user_id, payload=payload.survey
    )


@user_router.post("/edit_survey", response_model=SaveSurveyResponse)
def edit_survey(
    payload: SaveSurveyRequest, db: Session = Depends(get_db)
) -> SaveSurveyResponse:
    if not payload.survey.surveyId:
        raise HTTPException(status_code=400, detail="surveyId required")
    result = survey_service.edit_survey(
        db, host_id=settings.current_user_id, payload=payload.survey
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Survey not found")
    return result


@user_router.post("/duplicate_survey", response_model=SurveyIdResultResponse)
def duplicate_survey(
    payload: SurveyIdRequest, db: Session = Depends(get_db)
) -> SurveyIdResultResponse:
    result = survey_service.duplicate_survey(
        db, host_id=settings.current_user_id, survey_id=payload.surveyId
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Survey not found")
    return result


@user_router.post("/batch_star_survey", response_model=IdsResponse)
def batch_star_survey(
    payload: SurveyIdsRequest, db: Session = Depends(get_db)
) -> IdsResponse:
    return survey_service.batch_star_survey(
        db, host_id=settings.current_user_id, survey_ids=payload.surveyIds
    )


@user_router.post("/batch_delete_survey", response_model=IdsResponse)
def batch_delete_survey(
    payload: SurveyIdsRequest, db: Session = Depends(get_db)
) -> IdsResponse:
    return survey_service.batch_delete_survey(
        db, host_id=settings.current_user_id, survey_ids=payload.surveyIds
    )


@user_router.post("/close_survey", response_model=SurveyIdResultResponse)
def close_survey(
    payload: SurveyIdRequest, db: Session = Depends(get_db)
) -> SurveyIdResultResponse:
    result = survey_service.close_survey(
        db, host_id=settings.current_user_id, survey_id=payload.surveyId
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Survey not found")
    return result


@poll_router.get("/{meeting_id}/v2", response_model=MeetingPollListResponse)
def list_polls_for_meeting(
    meeting_id: str, db: Session = Depends(get_db)
) -> MeetingPollListResponse:
    return survey_service.list_polls_for_meeting(
        db, host_id=settings.current_user_id, meeting_id=meeting_id
    )


@poll_router.get(
    "/meeting_history/{meeting_id}/v2", response_model=MeetingPollHistoryResponse
)
def list_meeting_poll_history(
    meeting_id: str,
    startTime: str | None = None,
    endTime: str | None = None,
) -> MeetingPollHistoryResponse:
    # No real launch history yet — empty list keeps the FE empty-state happy.
    _ = (meeting_id, startTime, endTime)
    return MeetingPollHistoryResponse(result=[])


def _to_launch_state(
    survey_id: str,
    launched_at: datetime | None,
    ended_at: datetime | None,
) -> PollLaunchStateResponse:
    def to_ms(dt: datetime | None) -> int | None:
        if dt is None:
            return None
        return int(dt.timestamp() * 1000)

    return PollLaunchStateResponse(
        result=PollLaunchStateResult(
            surveyId=survey_id,
            launchedAt=to_ms(launched_at),
            endedAt=to_ms(ended_at),
        )
    )


@poll_router.post(
    "/{meeting_id}/{survey_id}/attach", response_model=PollLaunchStateResponse
)
def attach_meeting_poll(
    meeting_id: str, survey_id: str, db: Session = Depends(get_db)
) -> PollLaunchStateResponse:
    ok = survey_service.attach_meeting_poll(
        db, host_id=settings.current_user_id, meeting_id=meeting_id, survey_id=survey_id
    )
    if not ok:
        raise HTTPException(status_code=404, detail="Poll not found")
    return _to_launch_state(survey_id, None, None)


@poll_router.post(
    "/{meeting_id}/{survey_id}/launch", response_model=PollLaunchStateResponse
)
def launch_meeting_poll(
    meeting_id: str, survey_id: str, db: Session = Depends(get_db)
) -> PollLaunchStateResponse:
    state = survey_service.launch_meeting_poll(
        db, host_id=settings.current_user_id, meeting_id=meeting_id, survey_id=survey_id
    )
    if state is None:
        raise HTTPException(status_code=404, detail="Poll not found")
    sid, launched_at, ended_at = state
    return _to_launch_state(sid, launched_at, ended_at)


@poll_router.post(
    "/{meeting_id}/{survey_id}/end", response_model=PollLaunchStateResponse
)
def end_meeting_poll(
    meeting_id: str, survey_id: str, db: Session = Depends(get_db)
) -> PollLaunchStateResponse:
    state = survey_service.end_meeting_poll(
        db, host_id=settings.current_user_id, meeting_id=meeting_id, survey_id=survey_id
    )
    if state is None:
        raise HTTPException(status_code=404, detail="Poll not found")
    sid, launched_at, ended_at = state
    return _to_launch_state(sid, launched_at, ended_at)




@meeting_router.get("/{meeting_id}/survey", response_model=ParticipantSurveyResponse)
def get_meeting_survey(
    meeting_id: str, db: Session = Depends(get_db)
) -> ParticipantSurveyResponse:
    return survey_service.get_meeting_survey(
        db, host_id=settings.current_user_id, meeting_id=meeting_id
    )


@meeting_router.post("/{meeting_id}/survey", response_model=ParticipantSurveyResponse)
def attach_meeting_survey(
    meeting_id: str,
    payload: AttachSurveyRequest,
    db: Session = Depends(get_db),
) -> ParticipantSurveyResponse:
    result = survey_service.attach_meeting_survey(
        db,
        host_id=settings.current_user_id,
        meeting_id=meeting_id,
        survey_id=payload.surveyId,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Survey not found")
    return result


@meeting_router.patch("/{meeting_id}/survey", response_model=ParticipantSurveyResponse)
def update_meeting_survey(
    meeting_id: str,
    payload: UpdateMeetingSurveyRequest,
    db: Session = Depends(get_db),
) -> ParticipantSurveyResponse:
    result = survey_service.update_meeting_survey(
        db,
        host_id=settings.current_user_id,
        meeting_id=meeting_id,
        show_in_browser=payload.showInBrowser,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="No survey attached")
    return result


@meeting_router.delete("/{meeting_id}/survey")
def detach_meeting_survey(
    meeting_id: str, db: Session = Depends(get_db)
) -> dict:
    ok = survey_service.detach_meeting_survey(
        db, host_id=settings.current_user_id, meeting_id=meeting_id
    )
    if not ok:
        raise HTTPException(status_code=404, detail="No survey attached")
    return {"status": True}
