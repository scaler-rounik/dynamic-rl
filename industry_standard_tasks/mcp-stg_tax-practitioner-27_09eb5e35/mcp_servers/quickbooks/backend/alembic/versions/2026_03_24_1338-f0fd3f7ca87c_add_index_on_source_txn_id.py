"""add_index_on_source_txn_id

Revision ID: f0fd3f7ca87c
Revises: 5feb7eb6d65c
Create Date: 2026-03-24 13:38:05.992783

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'f0fd3f7ca87c'
down_revision: Union[str, None] = '5feb7eb6d65c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('transactions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_transactions_source_txn_id'), ['source_txn_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('transactions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_transactions_source_txn_id'))
