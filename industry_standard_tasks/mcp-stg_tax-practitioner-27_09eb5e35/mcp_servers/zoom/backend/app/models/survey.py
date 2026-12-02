"""Surveys, polls, and quizzes — owner-scoped library + per-meeting links."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Survey(Base):
    __tablename__ = "surveys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    survey_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    host_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    internal_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 2=Poll, 3=Quiz, 4=Survey
    type: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    # 0=open, 1=closed
    status: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    anonymous: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    numbered_questions: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    show_question_type: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    feedback_after_submission: Mapped[str] = mapped_column(Text, nullable=False, default="")
    published: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    starred: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    background_color: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    header_image_url: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    main_language: Mapped[str] = mapped_column(String(16), nullable=False, default="en-US")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)


class SurveyQuestion(Base):
    __tablename__ = "survey_questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    question_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    survey_id: Mapped[int] = mapped_column(
        ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False, index=True
    )
    display_order: Mapped[int] = mapped_column("display_order", Integer, nullable=False, default=1)
    name: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 0=single, 1=multi, 4=short, 5=long, 6=fill in the blank
    type: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    required: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    show_as_dropdown: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    add_weight_to_choices: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    support_bo: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    question_sub_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    question_tips: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    min_check: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_check: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    min_character: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_character: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    case_sensitive: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # JSON-encoded list of choice_id strings
    correct_answer_ids: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class SurveyChoice(Base):
    __tablename__ = "survey_choices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    choice_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    question_id: Mapped[int] = mapped_column(
        ForeignKey("survey_questions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    display_order: Mapped[int] = mapped_column("display_order", Integer, nullable=False, default=1)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    label: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    weight: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)


class SurveySkipLogic(Base):
    __tablename__ = "survey_skip_logic"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    question_id: Mapped[int] = mapped_column(
        ForeignKey("survey_questions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    choice_id: Mapped[int] = mapped_column(
        ForeignKey("survey_choices.id", ondelete="CASCADE"), nullable=False
    )
    target_question_id: Mapped[int | None] = mapped_column(
        ForeignKey("survey_questions.id", ondelete="SET NULL")
    )


class SurveyResponse(Base):
    __tablename__ = "survey_responses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    survey_id: Mapped[int] = mapped_column(
        ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False, index=True
    )
    respondent_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )


class SurveyMeetingLink(Base):
    __tablename__ = "survey_meeting_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    survey_id: Mapped[int] = mapped_column(
        ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False, index=True
    )
    meeting_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    show_in_browser: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    launched_at: Mapped[datetime | None] = mapped_column(DateTime)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime)
