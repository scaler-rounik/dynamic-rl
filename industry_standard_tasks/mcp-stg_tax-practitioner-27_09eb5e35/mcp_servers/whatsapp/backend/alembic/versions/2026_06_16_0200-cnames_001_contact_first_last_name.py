"""add first_name / last_name columns to contacts

The contacts table previously stored only a single ``saved_name`` column, so
the edit-contact form had to split that back into First / Last name on the
client by whitespace. That breaks when the First name itself contains spaces
(e.g. "awdawd 123") — re-opening the form put "123" into Last name.

This migration adds explicit columns and backfills them from the existing
``saved_name`` using the same first-space heuristic the client had used.

Revision ID: cnames_001
Revises: cgdesc_001
Create Date: 2026-06-16 02:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "cnames_001"
down_revision: Union[str, None] = "cgdesc_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("contacts", sa.Column("first_name", sa.String(length=80), nullable=True))
    op.add_column("contacts", sa.Column("last_name", sa.String(length=80), nullable=True))
    # Backfill from saved_name using the existing heuristic (split on first
    # whitespace run). Lossy for names with spaces in the first part, but
    # there's no way to recover that — it's exactly the bug being fixed.
    op.execute(
        """
        UPDATE contacts
        SET
          first_name = CASE
            WHEN saved_name IS NULL OR TRIM(saved_name) = '' THEN NULL
            WHEN INSTR(TRIM(saved_name), ' ') = 0 THEN TRIM(saved_name)
            ELSE SUBSTR(TRIM(saved_name), 1, INSTR(TRIM(saved_name), ' ') - 1)
          END,
          last_name = CASE
            WHEN saved_name IS NULL OR TRIM(saved_name) = '' THEN NULL
            WHEN INSTR(TRIM(saved_name), ' ') = 0 THEN NULL
            ELSE TRIM(SUBSTR(TRIM(saved_name), INSTR(TRIM(saved_name), ' ') + 1))
          END
        """
    )


def downgrade() -> None:
    op.drop_column("contacts", "last_name")
    op.drop_column("contacts", "first_name")
