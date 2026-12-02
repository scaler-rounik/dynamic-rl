"""add_applied_rule_id_to_bank_transactions

Revision ID: 4befa1521015
Revises: merge_heads_20260326
Create Date: 2026-03-26 17:16:57.721212

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4befa1521015'
down_revision: Union[str, None] = 'merge_heads_20260326'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('bank_transactions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('applied_rule_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key('fk_bank_txn_rule', 'bank_rules', ['applied_rule_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    with op.batch_alter_table('bank_transactions', schema=None) as batch_op:
        batch_op.drop_constraint('fk_bank_txn_rule', type_='foreignkey')
        batch_op.drop_column('applied_rule_id')
