"""add_audio_interpretation_fields

Revision ID: add_audio_interp_001
Revises: add_meeting_enc_001
Create Date: 2026-04-30 18:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "add_audio_interp_001"
down_revision: Union[str, None] = "add_meeting_enc_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "meetings",
        sa.Column(
            "enable_language_interpretation",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "meetings",
        sa.Column(
            "sign_language_interpretation",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )


def downgrade() -> None:
    op.drop_column("meetings", "enable_language_interpretation")
    op.drop_column("meetings", "sign_language_interpretation")
