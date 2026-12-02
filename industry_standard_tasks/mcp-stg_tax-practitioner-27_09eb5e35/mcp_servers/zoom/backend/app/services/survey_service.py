"""Persistence layer for the surveys API."""

from __future__ import annotations

import base64
import json
import secrets
from collections import defaultdict
from datetime import datetime
from typing import Iterable

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.survey import (
    Survey,
    SurveyChoice,
    SurveyMeetingLink,
    SurveyQuestion,
    SurveyResponse,
)
from app.models.user import User
from app.schemas.survey import (
    AllTypeCountResponse,
    AllTypeCountResult,
    BackgroundColor,
    IdsResponse,
    IdsResult,
    ImageData,
    MeetingBasicInfo,
    MeetingPollListResponse,
    MeetingPollListResult,
    ParticipantSurvey,
    ParticipantSurveyResponse,
    PossibleAnswer,
    QuestionOptions,
    RightAnswer,
    SaveSurveyBody,
    SaveSurveyResponse,
    SaveSurveyResult,
    SelfSurveyCount,
    SettingResponse,
    SettingResult,
    SurveyDetail,
    SurveyDetailResponse,
    SurveyIdResultResponse,
    SurveyListItem,
    SurveyListRequest,
    SurveyListResponse,
    SurveyListResult,
    SurveyQuestionRead,
    VoiceData,
    VotedCountResponse,
)


def _new_zoom_id() -> str:
    """Generate a Zoom-style URL-safe base64 id (22 chars, no padding)."""
    return base64.urlsafe_b64encode(secrets.token_bytes(16)).rstrip(b"=").decode("ascii")

# Sort columns mapping (mirrors Zoom's `sortColumn` integer enum)
# 1 = name, 7 = modify_time, 8 = owner. Others fall back to modify_time.
_SORT_COLUMNS = {
    1: Survey.name,
    7: Survey.updated_at,
}

# Display formatter, e.g. "Apr 30, 2026 05:50 PM"
_TIME_DISPLAY_FMT = "%b %d, %Y %I:%M %p"


def _epoch_ms(dt: datetime | None) -> int:
    if dt is None:
        return 0
    return int(dt.timestamp() * 1000)


def _show_time(dt: datetime | None) -> str:
    if dt is None:
        return ""
    return dt.strftime(_TIME_DISPLAY_FMT)


def _owner_account_id(host: User | None) -> str:
    return f"acct-{host.id}" if host else ""


def _owner_id(host: User | None) -> str:
    return f"user-{host.id}" if host else ""


def _to_list_item(survey: Survey, host: User | None) -> SurveyListItem:
    return SurveyListItem(
        surveyId=survey.survey_id,
        name=survey.name,
        internalName=survey.internal_name,
        description=survey.description,
        type=survey.type,
        status=survey.status,
        anonymous=bool(survey.anonymous),
        published=bool(survey.published),
        starred=bool(survey.starred),
        questionCount=_question_count(survey),
        responseCount=getattr(survey, "_response_count_cached", 0),
        ownerAccountId=_owner_account_id(host),
        ownerId=_owner_id(host),
        ownerFirstName=(host.first_name or "") if host else "",
        ownerLastName=(host.last_name or "") if host else "",
        ownerName=(host.display_name or "") if host else "",
        createTime=_epoch_ms(survey.created_at),
        modifyTime=_epoch_ms(survey.updated_at),
        editTime=_epoch_ms(survey.updated_at),
        createTimeShow=_show_time(survey.created_at),
        editTimeShow=_show_time(survey.updated_at),
    )


def _question_count(survey: Survey) -> int:
    """Question count cached on the row at write-time would be ideal, but for
    now we rely on the queries computing this in batch (see list_surveys)."""
    return getattr(survey, "_question_count_cached", 0)


def list_surveys(
    db: Session,
    host_id: int,
    payload: SurveyListRequest,
    *,
    category_my: bool,
) -> SurveyListResponse:
    """Return paged surveys for the library list view.

    `category_my` forces a host_id filter (the My surveys tab); the All surveys
    tab still scopes to the current user since multi-account sharing isn't
    modelled in the clone.
    """

    host = db.execute(select(User).where(User.id == host_id)).scalar_one_or_none()

    stmt = select(Survey).where(
        Survey.host_id == host_id,
        Survey.deleted_at.is_(None),
    )

    if payload.types:
        stmt = stmt.where(Survey.type.in_(payload.types))
    if payload.starStatus is not None:
        stmt = stmt.where(Survey.starred == payload.starStatus)
    if payload.status is not None:
        stmt = stmt.where(Survey.status == payload.status)
    if payload.published is not None:
        stmt = stmt.where(Survey.published == payload.published)
    if payload.name:
        like = f"%{payload.name.lower()}%"
        stmt = stmt.where(func.lower(Survey.name).like(like))

    sort_col = _SORT_COLUMNS.get(payload.sortColumn, Survey.updated_at)
    stmt = stmt.order_by(sort_col.asc() if payload.sortAsc else sort_col.desc())

    page = max(payload.page, 1)
    size = max(payload.pageSize, 1)
    start = (page - 1) * size

    total = db.execute(
        select(func.count()).select_from(stmt.subquery())
    ).scalar_one()
    page_rows = list(db.execute(stmt.limit(size).offset(start)).scalars())

    # Batch-load question counts only for the rows we're returning.
    page_ids = [s.id for s in page_rows]
    counts_map = _question_counts_by_survey(db, page_ids)
    response_counts_map = _response_counts_by_survey(db, page_ids)
    for s in page_rows:
        s._question_count_cached = counts_map.get(s.id, 0)  # type: ignore[attr-defined]
        s._response_count_cached = response_counts_map.get(s.id, 0)  # type: ignore[attr-defined]

    return SurveyListResponse(
        result=SurveyListResult(
            total=total,
            page=page,
            pageSize=size,
            contents=[_to_list_item(s, host) for s in page_rows],
        )
    )


def _question_counts_by_survey(db: Session, survey_ids: Iterable[int]) -> dict[int, int]:
    ids = list(survey_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(SurveyQuestion.survey_id, func.count(SurveyQuestion.id))
        .where(SurveyQuestion.survey_id.in_(ids))
        .group_by(SurveyQuestion.survey_id)
    ).all()
    return {row[0]: row[1] for row in rows}


def _response_counts_by_survey(db: Session, survey_ids: Iterable[int]) -> dict[int, int]:
    ids = list(survey_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(SurveyResponse.survey_id, func.count(SurveyResponse.id))
        .where(SurveyResponse.survey_id.in_(ids))
        .group_by(SurveyResponse.survey_id)
    ).all()
    return {row[0]: row[1] for row in rows}


def all_type_counts(db: Session, host_id: int) -> AllTypeCountResponse:
    """Counts shown above the tab bar — one call backs the badge/limit display."""
    rows = db.execute(
        select(Survey.type, func.count(Survey.id))
        .where(Survey.host_id == host_id, Survey.deleted_at.is_(None))
        .group_by(Survey.type)
    ).all()
    by_type = {row[0]: row[1] for row in rows}
    survey_count = by_type.get(4, 0)
    poll_count = by_type.get(2, 0) + by_type.get(3, 0)
    return AllTypeCountResponse(
        result=AllTypeCountResult(
            selfSurveyCount=SelfSurveyCount(
                surveyCount=survey_count, pollCount=poll_count
            )
        )
    )


def voted_count(db: Session, host_id: int, survey_id: str) -> VotedCountResponse:
    """Number of submitted responses for a survey owned by the caller."""
    survey = db.execute(
        select(Survey).where(
            Survey.survey_id == survey_id,
            Survey.host_id == host_id,
            Survey.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if survey is None:
        return VotedCountResponse(status=False, errorCode=404, errorMessage="not found", result=0)
    count = db.execute(
        select(func.count(SurveyResponse.id)).where(SurveyResponse.survey_id == survey.id)
    ).scalar_one()
    return VotedCountResponse(result=int(count or 0))


def _build_question_options(
    q: SurveyQuestion, choices: list[SurveyChoice]
) -> QuestionOptions:
    answers = [
        PossibleAnswer(
            id=c.choice_id,
            value=c.value,
            label=c.label,
            order=c.display_order,
            weight=c.weight,
        )
        for c in sorted(choices, key=lambda c: c.display_order)
    ]
    # Reconstruct rightAnswers from the persisted JSON list of choice ids so
    # quiz mode round-trips. We only emit the subset that still maps to a
    # known choice (drops stale ids), and fill `order` from the matching
    # PossibleAnswer.
    try:
        raw_ids = json.loads(q.correct_answer_ids or "[]")
    except (TypeError, ValueError):
        raw_ids = []
    by_id = {a.id: a for a in answers}
    right_answers = [
        RightAnswer(id=str(rid), order=by_id[str(rid)].order)
        for rid in raw_ids
        if str(rid) in by_id
    ]
    return QuestionOptions(
        questionSubName=q.question_sub_name,
        questionTips=q.question_tips,
        required=bool(q.required),
        imageData=ImageData(),
        voiceData=VoiceData(),
        possibleAnswers=answers,
        showAsDropdown=bool(q.show_as_dropdown),
        addWeightToChoices=bool(q.add_weight_to_choices),
        supportBO=bool(q.support_bo),
        minCheck=q.min_check,
        maxCheck=q.max_check,
        minCharacter=q.min_character,
        maxCharacter=q.max_character,
        caseSensitive=bool(q.case_sensitive),
        rightAnswers=right_answers or None,
    )


def _to_question_read(
    q: SurveyQuestion,
    choices: list[SurveyChoice],
    survey: Survey,
    host: User | None,
) -> SurveyQuestionRead:
    return SurveyQuestionRead(
        name=q.name,
        type=q.type,
        order=q.display_order,
        question_id=q.question_id,
        survey_id=survey.survey_id,
        creator_id=_owner_id(host),
        owner_account_id=_owner_account_id(host),
        owner_id=_owner_id(host),
        create_time=_epoch_ms(q.created_at),
        modify_time=_epoch_ms(q.updated_at),
        edit_time=_epoch_ms(q.updated_at),
        question_options=_build_question_options(q, choices),
    )


def _build_detail(
    survey: Survey,
    questions: list[SurveyQuestion],
    choices_map: dict[int, list[SurveyChoice]],
    host: User | None,
    link: SurveyMeetingLink | None = None,
) -> SurveyDetail:
    sorted_qs = sorted(questions, key=lambda q: q.display_order)
    return SurveyDetail(
        surveyId=survey.survey_id,
        name=survey.name,
        internalName=survey.internal_name,
        description=survey.description,
        type=survey.type,
        status=survey.status,
        anonymous=bool(survey.anonymous),
        numberedQuestions=bool(survey.numbered_questions),
        showQuestionType=bool(survey.show_question_type),
        feedbackAfterSubmission=survey.feedback_after_submission,
        published=bool(survey.published),
        starred=bool(survey.starred),
        questionCount=len(questions),
        ownerAccountId=_owner_account_id(host),
        ownerId=_owner_id(host),
        ownerName=(host.display_name or "") if host else "",
        creatorId=_owner_id(host),
        createTime=_epoch_ms(survey.created_at),
        modifyTime=_epoch_ms(survey.updated_at),
        editTime=_epoch_ms(survey.updated_at),
        backgroundColor=BackgroundColor(
            selectedColor=survey.background_color,
            customizeColors=[],
        ),
        mainLanguage=survey.main_language,
        language=survey.main_language,
        questions=[_to_question_read(q, choices_map.get(q.id, []), survey, host) for q in sorted_qs],
        publicLinkInstanceId=survey.survey_id,
        ownerAccountName="",
        launchedAt=_epoch_ms(link.launched_at) if link and link.launched_at else None,
        endedAt=_epoch_ms(link.ended_at) if link and link.ended_at else None,
    )


def get_survey(
    db: Session, host_id: int, survey_id: str
) -> SurveyDetailResponse | None:
    survey = db.execute(
        select(Survey).where(
            Survey.survey_id == survey_id,
            Survey.host_id == host_id,
            Survey.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if survey is None:
        return None

    host = db.execute(select(User).where(User.id == host_id)).scalar_one_or_none()
    questions = list(
        db.execute(
            select(SurveyQuestion).where(SurveyQuestion.survey_id == survey.id)
        ).scalars()
    )
    choices_map = _choices_by_question(db, [q.id for q in questions])
    return SurveyDetailResponse(
        result=_build_detail(survey, questions, choices_map, host)
    )


def _choices_by_question(
    db: Session, question_ids: list[int]
) -> dict[int, list[SurveyChoice]]:
    if not question_ids:
        return {}
    rows = db.execute(
        select(SurveyChoice).where(SurveyChoice.question_id.in_(question_ids))
    ).scalars()
    grouped: dict[int, list[SurveyChoice]] = defaultdict(list)
    for c in rows:
        grouped[c.question_id].append(c)
    return grouped


def get_setting() -> SettingResponse:
    return SettingResponse(result=SettingResult())


# ---------------------------------------------------------------- meeting view


def _list_for_meeting(
    db: Session, host_id: int, meeting_id: str, types: list[int]
) -> MeetingPollListResponse:
    host = db.execute(select(User).where(User.id == host_id)).scalar_one_or_none()

    stmt = select(Survey).where(
        Survey.host_id == host_id,
        Survey.deleted_at.is_(None),
        Survey.type.in_(types),
    )
    rows = list(db.execute(stmt).scalars())

    question_ids_per_survey = _questions_by_survey(db, [s.id for s in rows])
    all_q_ids = [qid for ids in question_ids_per_survey.values() for qid in ids]
    choices_map = _choices_by_question(db, all_q_ids)
    questions_map = _questions_objects_by_survey(db, [s.id for s in rows])

    # Fetch existing per-meeting launch/end state for these polls.
    link_rows = list(
        db.execute(
            select(SurveyMeetingLink).where(
                SurveyMeetingLink.meeting_id == meeting_id,
                SurveyMeetingLink.survey_id.in_([s.id for s in rows]),
            )
        ).scalars()
    )
    links_by_survey = {link.survey_id: link for link in link_rows}

    details = [
        _build_detail(
            s,
            questions_map.get(s.id, []),
            choices_map,
            host,
            link=links_by_survey.get(s.id),
        )
        for s in rows
    ]

    topic = "Personal Meeting Room"
    pmi = ""
    host_name = ""
    if host is not None:
        topic = f"{host.display_name}'s Personal Meeting Room"
        pmi = host.pmi or meeting_id
        host_name = host.display_name

    return MeetingPollListResponse(
        result=MeetingPollListResult(
            surveyList=details,
            meetingBasicInfo=MeetingBasicInfo(
                topic=topic,
                meetingNumberF=_format_meeting_number(pmi or meeting_id),
                hostDisplayName=host_name,
            ),
            count=len(details),
            libraryCount=len(details),
        )
    )


def list_polls_for_meeting(
    db: Session, host_id: int, meeting_id: str
) -> MeetingPollListResponse:
    """Backs the meeting → Polls/Quizzes Upcoming list (type 2/3)."""
    return _list_for_meeting(db, host_id, meeting_id, [2, 3])


def _format_meeting_number(num: str) -> str:
    digits = "".join(ch for ch in num if ch.isdigit())
    if len(digits) >= 10:
        return f"{digits[:3]} {digits[3:7]} {digits[7:]}"
    return num


def _questions_by_survey(
    db: Session, survey_ids: list[int]
) -> dict[int, list[int]]:
    if not survey_ids:
        return {}
    rows = db.execute(
        select(SurveyQuestion.survey_id, SurveyQuestion.id).where(
            SurveyQuestion.survey_id.in_(survey_ids)
        )
    ).all()
    grouped: dict[int, list[int]] = defaultdict(list)
    for survey_id, qid in rows:
        grouped[survey_id].append(qid)
    return grouped


def _questions_objects_by_survey(
    db: Session, survey_ids: list[int]
) -> dict[int, list[SurveyQuestion]]:
    if not survey_ids:
        return {}
    rows = db.execute(
        select(SurveyQuestion).where(SurveyQuestion.survey_id.in_(survey_ids))
    ).scalars()
    grouped: dict[int, list[SurveyQuestion]] = defaultdict(list)
    for q in rows:
        grouped[q.survey_id].append(q)
    return grouped


# ---------------------------------------------------------------- write path


def add_survey(db: Session, host_id: int, payload: SaveSurveyBody) -> SaveSurveyResponse:
    survey_id = _new_zoom_id()
    now = datetime.utcnow()
    survey = Survey(
        survey_id=survey_id,
        host_id=host_id,
        name=payload.name,
        internal_name=payload.internalName,
        description=payload.description,
        type=payload.type,
        status=payload.status,
        anonymous=int(payload.anonymous),
        numbered_questions=int(payload.numberedQuestions),
        show_question_type=int(payload.showQuestionType),
        feedback_after_submission=payload.feedbackAfterSubmission,
        published=payload.published,
        starred=0,
        background_color=(payload.backgroundColor.selectedColor if payload.backgroundColor else ""),
        main_language=payload.mainLanguage,
        created_at=now,
        updated_at=now,
    )
    db.add(survey)
    db.flush()  # populate survey.id
    _replace_questions(db, survey, payload, now)
    db.commit()
    return SaveSurveyResponse(result=SaveSurveyResult(surveyId=survey_id))


def edit_survey(
    db: Session, host_id: int, payload: SaveSurveyBody
) -> SaveSurveyResponse | None:
    survey = db.execute(
        select(Survey).where(
            Survey.survey_id == payload.surveyId,
            Survey.host_id == host_id,
            Survey.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if survey is None:
        return None

    now = datetime.utcnow()
    survey.name = payload.name
    survey.internal_name = payload.internalName
    survey.description = payload.description
    # Type *can* change when a Poll is toggled into a Quiz mid-edit.
    survey.type = payload.type
    survey.status = payload.status
    survey.published = payload.published
    survey.anonymous = int(payload.anonymous)
    survey.numbered_questions = int(payload.numberedQuestions)
    survey.show_question_type = int(payload.showQuestionType)
    survey.feedback_after_submission = payload.feedbackAfterSubmission
    if payload.backgroundColor is not None:
        survey.background_color = payload.backgroundColor.selectedColor
    survey.main_language = payload.mainLanguage
    survey.updated_at = now
    _replace_questions(db, survey, payload, now)
    db.commit()
    return SaveSurveyResponse(result=SaveSurveyResult(surveyId=payload.surveyId))


def _replace_questions(
    db: Session, survey: Survey, payload: SaveSurveyBody, now: datetime
) -> None:
    """Drop + re-insert the question/choice tree for the given survey.

    Cascade deletes wipe `survey_choices` and `survey_skip_logic` automatically.
    Replacing rather than diffing keeps the writer simple and matches Zoom's
    behaviour, which assigns fresh ids on every save when the client doesn't
    supply one.
    """
    db.execute(delete(SurveyQuestion).where(SurveyQuestion.survey_id == survey.id))

    for q_in in payload.questions:
        opts = q_in.question_options
        question = SurveyQuestion(
            question_id=q_in.question_id or _new_zoom_id(),
            survey_id=survey.id,
            display_order=q_in.order,
            name=q_in.name,
            type=q_in.type,
            required=int(opts.required),
            show_as_dropdown=int(opts.showAsDropdown),
            add_weight_to_choices=int(opts.addWeightToChoices),
            support_bo=int(opts.supportBO),
            question_sub_name=opts.questionSubName,
            question_tips=opts.questionTips,
            min_check=opts.minCheck,
            max_check=opts.maxCheck,
            min_character=opts.minCharacter,
            max_character=opts.maxCharacter,
            case_sensitive=int(opts.caseSensitive),
            correct_answer_ids=json.dumps(
                [r.id for r in (opts.rightAnswers or []) if r.id]
            ),
            created_at=now,
            updated_at=now,
        )
        db.add(question)
        db.flush()

        for ans in opts.possibleAnswers:
            db.add(
                SurveyChoice(
                    choice_id=ans.id or _new_zoom_id(),
                    question_id=question.id,
                    display_order=ans.order,
                    value=ans.value,
                    label=ans.label,
                    weight=ans.weight,
                )
            )


# ---------------------------------------------------------------- row actions


def _survey_for_host(db: Session, host_id: int, survey_id: str) -> Survey | None:
    return db.execute(
        select(Survey).where(
            Survey.survey_id == survey_id,
            Survey.host_id == host_id,
            Survey.deleted_at.is_(None),
        )
    ).scalar_one_or_none()


def duplicate_survey(
    db: Session, host_id: int, survey_id: str
) -> SurveyIdResultResponse | None:
    src = _survey_for_host(db, host_id, survey_id)
    if src is None:
        return None

    now = datetime.utcnow()
    new_id = _new_zoom_id()
    copy = Survey(
        survey_id=new_id,
        host_id=host_id,
        name=f"{src.name} Copy",
        internal_name=src.internal_name,
        description=src.description,
        type=src.type,
        status=0,
        anonymous=src.anonymous,
        numbered_questions=src.numbered_questions,
        show_question_type=src.show_question_type,
        feedback_after_submission=src.feedback_after_submission,
        published=src.published,
        starred=0,
        background_color=src.background_color,
        header_image_url=src.header_image_url,
        main_language=src.main_language,
        created_at=now,
        updated_at=now,
    )
    db.add(copy)
    db.flush()

    src_questions = list(
        db.execute(
            select(SurveyQuestion).where(SurveyQuestion.survey_id == src.id)
        ).scalars()
    )
    src_choices_map = _choices_by_question(db, [q.id for q in src_questions])

    for q in sorted(src_questions, key=lambda q: q.display_order):
        new_q = SurveyQuestion(
            question_id=_new_zoom_id(),
            survey_id=copy.id,
            display_order=q.display_order,
            name=q.name,
            type=q.type,
            required=q.required,
            show_as_dropdown=q.show_as_dropdown,
            add_weight_to_choices=q.add_weight_to_choices,
            support_bo=q.support_bo,
            question_sub_name=q.question_sub_name,
            question_tips=q.question_tips,
            min_check=q.min_check,
            max_check=q.max_check,
            min_character=q.min_character,
            max_character=q.max_character,
            case_sensitive=q.case_sensitive,
            correct_answer_ids="[]",  # quiz answers don't carry into a duplicate
            created_at=now,
            updated_at=now,
        )
        db.add(new_q)
        db.flush()
        for c in sorted(src_choices_map.get(q.id, []), key=lambda c: c.display_order):
            db.add(
                SurveyChoice(
                    choice_id=_new_zoom_id(),
                    question_id=new_q.id,
                    display_order=c.display_order,
                    value=c.value,
                    label=c.label,
                    weight=c.weight,
                )
            )

    db.commit()
    return SurveyIdResultResponse(result=SaveSurveyResult(surveyId=new_id))


def batch_star_survey(
    db: Session, host_id: int, survey_ids: list[str]
) -> IdsResponse:
    """Toggle the starred flag on each survey individually.

    Zoom's button is a toggle, so the simplest correct behaviour is to flip
    each row independently. The response shape mirrors what the FE relies on.
    """
    rows = list(
        db.execute(
            select(Survey).where(
                Survey.survey_id.in_(survey_ids),
                Survey.host_id == host_id,
                Survey.deleted_at.is_(None),
            )
        ).scalars()
    )
    now = datetime.utcnow()
    affected: list[str] = []
    for s in rows:
        s.starred = 0 if s.starred else 1
        s.updated_at = now
        affected.append(s.survey_id)
    db.commit()
    return IdsResponse(result=IdsResult(surveyIds=affected))


def batch_delete_survey(
    db: Session, host_id: int, survey_ids: list[str]
) -> IdsResponse:
    rows = list(
        db.execute(
            select(Survey).where(
                Survey.survey_id.in_(survey_ids),
                Survey.host_id == host_id,
                Survey.deleted_at.is_(None),
            )
        ).scalars()
    )
    now = datetime.utcnow()
    affected: list[str] = []
    for s in rows:
        s.deleted_at = now
        s.updated_at = now
        affected.append(s.survey_id)
    db.commit()
    return IdsResponse(result=IdsResult(surveyIds=affected))


def close_survey(
    db: Session, host_id: int, survey_id: str
) -> SurveyIdResultResponse | None:
    s = _survey_for_host(db, host_id, survey_id)
    if s is None:
        return None
    s.status = 1
    s.updated_at = datetime.utcnow()
    db.commit()
    return SurveyIdResultResponse(result=SaveSurveyResult(surveyId=s.survey_id))


# ---------------------------------------------------------------- participant survey


def _to_participant(link: SurveyMeetingLink, survey: Survey, q_count: int) -> ParticipantSurvey:
    return ParticipantSurvey(
        surveyId=survey.survey_id,
        name=survey.name,
        questionCount=q_count,
        anonymous=bool(survey.anonymous),
        showInBrowser=bool(link.show_in_browser),
    )


def get_meeting_survey(
    db: Session, host_id: int, meeting_id: str
) -> ParticipantSurveyResponse:
    link = db.execute(
        select(SurveyMeetingLink, Survey)
        .join(Survey, Survey.id == SurveyMeetingLink.survey_id)
        .where(
            SurveyMeetingLink.meeting_id == meeting_id,
            Survey.host_id == host_id,
            Survey.deleted_at.is_(None),
            Survey.type == 4,
        )
    ).first()
    if link is None:
        return ParticipantSurveyResponse(result=None)
    smlink, survey = link
    q_count = db.scalar(
        select(func.count(SurveyQuestion.id)).where(SurveyQuestion.survey_id == survey.id)
    ) or 0
    return ParticipantSurveyResponse(result=_to_participant(smlink, survey, q_count))


def attach_meeting_survey(
    db: Session, host_id: int, meeting_id: str, survey_id: str
) -> ParticipantSurveyResponse | None:
    survey = _survey_for_host(db, host_id, survey_id)
    if survey is None or survey.type != 4:
        return None
    owned_survey_ids = select(Survey.id).where(Survey.host_id == host_id)
    db.execute(
        delete(SurveyMeetingLink).where(
            SurveyMeetingLink.meeting_id == meeting_id,
            SurveyMeetingLink.survey_id.in_(owned_survey_ids),
        )
    )
    link = SurveyMeetingLink(survey_id=survey.id, meeting_id=meeting_id, show_in_browser=1)
    db.add(link)
    db.commit()
    return get_meeting_survey(db, host_id=host_id, meeting_id=meeting_id)


# ---------------------------------------------------------------- poll launch state


def _get_or_create_poll_link(
    db: Session, host_id: int, meeting_id: str, survey_id: str
) -> tuple[Survey, SurveyMeetingLink] | None:
    survey = _survey_for_host(db, host_id, survey_id)
    if survey is None or survey.type not in (2, 3):
        return None
    link = db.execute(
        select(SurveyMeetingLink).where(
            SurveyMeetingLink.meeting_id == meeting_id,
            SurveyMeetingLink.survey_id == survey.id,
        )
    ).scalar_one_or_none()
    if link is None:
        link = SurveyMeetingLink(
            survey_id=survey.id, meeting_id=meeting_id, show_in_browser=1
        )
        db.add(link)
        db.flush()
    return survey, link


def attach_meeting_poll(
    db: Session, host_id: int, meeting_id: str, survey_id: str
) -> bool:
    """Ensure a SurveyMeetingLink row exists for this poll/quiz."""
    if _get_or_create_poll_link(db, host_id, meeting_id, survey_id) is None:
        return False
    db.commit()
    return True


def launch_meeting_poll(
    db: Session, host_id: int, meeting_id: str, survey_id: str
) -> tuple[str, datetime, datetime | None] | None:
    pair = _get_or_create_poll_link(db, host_id, meeting_id, survey_id)
    if pair is None:
        return None
    survey, link = pair
    link.launched_at = datetime.utcnow()
    link.ended_at = None
    db.commit()
    return survey.survey_id, link.launched_at, link.ended_at


def end_meeting_poll(
    db: Session, host_id: int, meeting_id: str, survey_id: str
) -> tuple[str, datetime, datetime] | None:
    pair = _get_or_create_poll_link(db, host_id, meeting_id, survey_id)
    if pair is None:
        return None
    survey, link = pair
    if link.launched_at is None:
        # Can't end a poll that was never launched — leaves an inconsistent
        # row otherwise.
        raise HTTPException(
            status_code=400, detail="Poll has not been launched"
        )
    link.ended_at = datetime.utcnow()
    db.commit()
    return survey.survey_id, link.launched_at, link.ended_at


def update_meeting_survey(
    db: Session, host_id: int, meeting_id: str, show_in_browser: bool
) -> ParticipantSurveyResponse | None:
    row = db.execute(
        select(SurveyMeetingLink, Survey)
        .join(Survey, Survey.id == SurveyMeetingLink.survey_id)
        .where(
            SurveyMeetingLink.meeting_id == meeting_id,
            Survey.host_id == host_id,
            Survey.deleted_at.is_(None),
            Survey.type == 4,
        )
    ).first()
    if row is None:
        return None
    link, _survey = row
    link.show_in_browser = 1 if show_in_browser else 0
    db.commit()
    return get_meeting_survey(db, host_id=host_id, meeting_id=meeting_id)


def detach_meeting_survey(
    db: Session, host_id: int, meeting_id: str
) -> bool:
    row = db.execute(
        select(SurveyMeetingLink)
        .join(Survey, Survey.id == SurveyMeetingLink.survey_id)
        .where(
            SurveyMeetingLink.meeting_id == meeting_id,
            Survey.host_id == host_id,
        )
    ).scalar_one_or_none()
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True
