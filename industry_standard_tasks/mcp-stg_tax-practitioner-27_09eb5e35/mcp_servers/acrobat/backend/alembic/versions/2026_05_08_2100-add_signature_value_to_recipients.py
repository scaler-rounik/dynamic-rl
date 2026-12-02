"""add_signature_value_to_recipients

Adds a nullable ``signature_value`` column to ``agreement_recipients`` so a
recipient can persist their end-of-document signature when the sender placed
no signature fields. The viewer renders this value as a footer SignatureBlock
on completed agreements.

Revision ID: add_signature_value_recipients_001
Revises: 96262193e8c4
Create Date: 2026-05-08 21:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_signature_value_recipients_001"
down_revision: Union[str, None] = "96262193e8c4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "agreement_recipients",
        sa.Column("signature_value", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("agreement_recipients", "signature_value")
