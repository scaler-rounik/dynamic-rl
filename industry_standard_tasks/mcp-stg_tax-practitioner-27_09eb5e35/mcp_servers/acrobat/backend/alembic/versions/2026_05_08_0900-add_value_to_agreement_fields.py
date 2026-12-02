"""add_value_to_agreement_fields

Adds a nullable ``value`` column to ``agreement_fields`` so the sender
can persist inline pre-fills for placed fields. The viewer's fillable-
fields layer hydrates from this column on load and writes back on each
field commit.

Recipient-side answers continue to live on ``agreement_field_submissions``
so the audit trail stays separate from sender authoring.

Revision ID: add_value_to_agreement_fields_001
Revises: add_comments_001
Create Date: 2026-05-08 09:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_value_to_agreement_fields_001"
down_revision: Union[str, None] = "add_comments_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "agreement_fields",
        sa.Column("value", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("agreement_fields", "value")
