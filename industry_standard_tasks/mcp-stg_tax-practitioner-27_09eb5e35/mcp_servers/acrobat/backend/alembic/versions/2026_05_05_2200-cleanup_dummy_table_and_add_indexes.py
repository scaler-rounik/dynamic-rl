"""cleanup_dummy_table_and_add_indexes

Drops the unused ``dummy_rl_env_mock_table`` (no API endpoint or service
references it; it was only ever populated by ``seed_mock_env.py`` which is
also being removed) and adds the missing indexes on ``agreement_fields``
that the prepare-to-send flow already relies on.

This revision also serves as the merge point for the two outstanding heads
(``add_uploaded_deleted_at_001`` and ``add_fill_sign_placements_001``) so
``alembic upgrade head`` resolves to a single tip again.

Revision ID: cleanup_dummy_and_indexes_001
Revises: add_uploaded_deleted_at_001, add_fill_sign_placements_001
Create Date: 2026-05-05 22:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'cleanup_dummy_and_indexes_001'
down_revision: Union[str, Sequence[str], None] = (
    'add_uploaded_deleted_at_001',
    'add_fill_sign_placements_001',
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- Drop the unused mock-env table ----------------------------------
    # Best-effort: SQLite is fine dropping the index inline with the table,
    # but if either is already missing (older DBs that never had it) we just
    # let the operation fail silently — the goal is "not present" not
    # "drop succeeded".
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "dummy_rl_env_mock_table" in inspector.get_table_names():
        op.drop_table("dummy_rl_env_mock_table")

    # --- Add missing indexes on agreement_fields -------------------------
    # Both columns are read-heavy during the prepare-to-send and recipient
    # signing flows; they were left un-indexed when the table was first
    # introduced.
    existing_indexes = {idx["name"] for idx in inspector.get_indexes("agreement_fields")}
    if "ix_agreement_fields_agreement_id" not in existing_indexes:
        op.create_index(
            "ix_agreement_fields_agreement_id",
            "agreement_fields",
            ["agreement_id"],
        )
    if "ix_agreement_fields_recipient_id" not in existing_indexes:
        op.create_index(
            "ix_agreement_fields_recipient_id",
            "agreement_fields",
            ["recipient_id"],
        )


def downgrade() -> None:
    # Recreate the table empty so a downgrade leaves the schema valid.
    op.create_table(
        "dummy_rl_env_mock_table",
        sa.Column("id", sa.Integer(), nullable=False, autoincrement=True),
        sa.Column("snapshot_id", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("snapshot_id"),
    )
    op.create_index(
        "ix_dummy_rl_env_mock_table_snapshot_id",
        "dummy_rl_env_mock_table",
        ["snapshot_id"],
        unique=True,
    )

    op.drop_index(
        "ix_agreement_fields_recipient_id",
        table_name="agreement_fields",
    )
    op.drop_index(
        "ix_agreement_fields_agreement_id",
        table_name="agreement_fields",
    )
