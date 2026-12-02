"""add_role_to_recipients

Adds a ``role`` column to ``agreement_recipients`` so each recipient on an
agreement is tagged as a "signer" (must sign) or "approver" (reviews and
approves; no signature required). Existing rows backfill to "signer" so the
prior behavior is preserved.

Revision ID: add_role_recipients_001
Revises: add_signature_value_recipients_001
Create Date: 2026-05-08 22:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_role_recipients_001"
down_revision: Union[str, None] = "add_signature_value_recipients_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "agreement_recipients",
        sa.Column(
            "role",
            sa.String(length=16),
            nullable=False,
            server_default="signer",
        ),
    )


def downgrade() -> None:
    op.drop_column("agreement_recipients", "role")
