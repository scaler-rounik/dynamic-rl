"""add attachment_url to broadcasts

Persists the optional image/data-URL attachment passed at send time so the
AudienceConversationView can render the full broadcast bubble (image + caption
+ CTA button) after the campaign was sent.

Revision ID: bc_attach_001
Revises: bc_metrics_001
Create Date: 2026-06-13 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "bc_attach_001"
down_revision: Union[str, None] = "bc_metrics_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("broadcasts", sa.Column("attachment_url", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("broadcasts", "attachment_url")
