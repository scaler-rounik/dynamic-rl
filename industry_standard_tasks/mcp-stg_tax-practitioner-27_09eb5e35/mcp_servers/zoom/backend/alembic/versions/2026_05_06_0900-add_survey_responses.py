"""add_survey_responses

Revision ID: add_survey_responses_001
Revises: 21615c3622eb
Create Date: 2026-05-06 09:00:00.000000

Creates the `survey_responses` table that backs the responses count shown on
the survey library list and the `get_survey_voted_count` endpoint. Then seeds
a deterministic spread of responses for every existing poll/quiz/survey so the
UI doesn't show "0" for content that's been around in the demo for days.

Counts are derived from a hash of the survey_id so the seed is reproducible
across resets — every poll lands in the 30–95 range, quizzes 18–60, surveys
10–45 (matching the rough engagement gradient Zoom shows in their demos).
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_survey_responses_001"
down_revision: Union[str, None] = "21615c3622eb"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _bucket(survey_id: str, lo: int, hi: int) -> int:
    h = int(hashlib.md5(survey_id.encode("utf-8")).hexdigest(), 16)
    span = hi - lo + 1
    return lo + (h % span)


def upgrade() -> None:
    op.create_table(
        "survey_responses",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "survey_id",
            sa.Integer(),
            sa.ForeignKey("surveys.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("respondent_id", sa.String(64), nullable=False, server_default=""),
        sa.Column("submitted_at", sa.DateTime(), nullable=False),
    )
    op.create_index(
        "ix_survey_responses_survey_id", "survey_responses", ["survey_id"]
    )

    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT id, survey_id, type, COALESCE(updated_at, created_at) AS anchor "
            "FROM surveys WHERE deleted_at IS NULL"
        )
    ).fetchall()

    inserts: list[dict] = []
    for row in rows:
        sid_pk, sid_str, stype, anchor = row[0], row[1], row[2], row[3]
        if stype == 2:  # poll
            count = _bucket(sid_str, 30, 95)
        elif stype == 3:  # quiz
            count = _bucket(sid_str, 18, 60)
        else:  # survey (type=4) and anything else
            count = _bucket(sid_str, 10, 45)

        if isinstance(anchor, str):
            try:
                base = datetime.fromisoformat(anchor)
            except ValueError:
                base = datetime.utcnow()
        elif isinstance(anchor, datetime):
            base = anchor
        else:
            base = datetime.utcnow()

        # Spread submissions over the 24h after the survey's anchor timestamp.
        for i in range(count):
            offset_minutes = (i * 7919) % (24 * 60)
            inserts.append(
                {
                    "survey_id": sid_pk,
                    "respondent_id": f"seed-{sid_str}-{i:03d}",
                    "submitted_at": base + timedelta(minutes=offset_minutes),
                }
            )

    if inserts:
        bind.execute(
            sa.text(
                "INSERT INTO survey_responses (survey_id, respondent_id, submitted_at) "
                "VALUES (:survey_id, :respondent_id, :submitted_at)"
            ),
            inserts,
        )


def downgrade() -> None:
    op.drop_index("ix_survey_responses_survey_id", table_name="survey_responses")
    op.drop_table("survey_responses")
