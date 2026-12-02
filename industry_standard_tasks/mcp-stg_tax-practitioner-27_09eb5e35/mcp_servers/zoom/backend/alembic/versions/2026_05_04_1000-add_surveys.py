"""add_surveys

Revision ID: add_surveys_001
Revises: seed_trashed_001
Create Date: 2026-05-04 10:00:00.000000

Creates the surveys / polls / quizzes schema mirroring Zoom's data model.
A single `surveys` row represents a Survey (type=4), Poll (type=2), or
Quiz (type=3). Questions and their possible answers live in dedicated tables;
quiz correct answers are stored on each question as a JSON array of choice ids.
The `survey_meeting_links` table backs the Personal Room → Polls/Quizzes view.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_surveys_001"
down_revision: Union[str, None] = "seed_trashed_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "surveys",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("survey_id", sa.String(64), nullable=False, unique=True),
        sa.Column(
            "host_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("internal_name", sa.String(255), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        # type: 2=Poll, 3=Quiz, 4=Survey
        sa.Column("type", sa.Integer(), nullable=False),
        # status: 0=open, 1=closed
        sa.Column("status", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("anonymous", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("numbered_questions", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("show_question_type", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "feedback_after_submission",
            sa.Text(),
            nullable=False,
            server_default="",
        ),
        sa.Column("published", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("starred", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("background_color", sa.String(32), nullable=False, server_default=""),
        sa.Column("header_image_url", sa.String(1024), nullable=False, server_default=""),
        sa.Column("main_language", sa.String(16), nullable=False, server_default="en-US"),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("deleted_at", sa.DateTime()),
    )
    op.create_index("ix_surveys_host_id", "surveys", ["host_id"])
    op.create_index("ix_surveys_type", "surveys", ["type"])
    op.create_index("ix_surveys_survey_id", "surveys", ["survey_id"])

    op.create_table(
        "survey_questions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("question_id", sa.String(64), nullable=False, unique=True),
        sa.Column(
            "survey_id",
            sa.Integer(),
            sa.ForeignKey("surveys.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("name", sa.Text(), nullable=False, server_default=""),
        # type: 0=single, 1=multi, 4=short, 5=long, 6=fill in the blank
        sa.Column("type", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("required", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("show_as_dropdown", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("add_weight_to_choices", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("support_bo", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("question_sub_name", sa.String(255), nullable=False, server_default=""),
        sa.Column("question_tips", sa.String(255), nullable=False, server_default=""),
        sa.Column("min_check", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_check", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("min_character", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_character", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("case_sensitive", sa.Integer(), nullable=False, server_default="0"),
        # JSON array of choice_id strings marked correct (quiz mode only)
        sa.Column("correct_answer_ids", sa.Text(), nullable=False, server_default="[]"),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )

    op.create_table(
        "survey_choices",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("choice_id", sa.String(64), nullable=False, unique=True),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("survey_questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("value", sa.Text(), nullable=False, server_default=""),
        sa.Column("label", sa.String(255), nullable=False, server_default=""),
        sa.Column("weight", sa.Float(), nullable=False, server_default="0"),
    )

    op.create_table(
        "survey_skip_logic",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("survey_questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "choice_id",
            sa.Integer(),
            sa.ForeignKey("survey_choices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # null target_question_id => skip to end of survey
        sa.Column(
            "target_question_id",
            sa.Integer(),
            sa.ForeignKey("survey_questions.id", ondelete="SET NULL"),
        ),
    )

    op.create_table(
        "survey_meeting_links",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "survey_id",
            sa.Integer(),
            sa.ForeignKey("surveys.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Stored as the Zoom-style meeting number string (e.g. PMI "8608074737")
        sa.Column("meeting_id", sa.String(32), nullable=False),
        sa.Column("launched_at", sa.DateTime()),
    )

    op.create_index("ix_survey_questions_survey_id", "survey_questions", ["survey_id"])
    op.create_index("ix_survey_choices_question_id", "survey_choices", ["question_id"])
    op.create_index("ix_survey_skip_question_id", "survey_skip_logic", ["question_id"])
    op.create_index("ix_survey_meeting_links_survey_id", "survey_meeting_links", ["survey_id"])
    op.create_index("ix_survey_meeting_links_meeting_id", "survey_meeting_links", ["meeting_id"])


def downgrade() -> None:
    op.drop_index("ix_survey_meeting_links_meeting_id", table_name="survey_meeting_links")
    op.drop_index("ix_survey_meeting_links_survey_id", table_name="survey_meeting_links")
    op.drop_index("ix_survey_skip_question_id", table_name="survey_skip_logic")
    op.drop_index("ix_survey_choices_question_id", table_name="survey_choices")
    op.drop_index("ix_survey_questions_survey_id", table_name="survey_questions")
    op.drop_table("survey_meeting_links")
    op.drop_table("survey_skip_logic")
    op.drop_table("survey_choices")
    op.drop_table("survey_questions")
    op.drop_index("ix_surveys_survey_id", table_name="surveys")
    op.drop_index("ix_surveys_type", table_name="surveys")
    op.drop_index("ix_surveys_host_id", table_name="surveys")
    op.drop_table("surveys")
