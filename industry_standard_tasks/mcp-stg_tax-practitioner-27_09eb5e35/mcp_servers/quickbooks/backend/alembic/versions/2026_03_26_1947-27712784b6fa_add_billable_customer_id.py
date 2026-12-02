"""add_billable_customer_id

Revision ID: 27712784b6fa
Revises: 4befa1521015
Create Date: 2026-03-26 19:47:02.089094

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '27712784b6fa'
down_revision: Union[str, None] = '4befa1521015'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('bank_transactions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('billable_customer_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key('fk_bank_txn_billable_cust', 'customers', ['billable_customer_id'], ['id'], ondelete='SET NULL')
        batch_op.drop_constraint('fk_bank_txn_rule', type_='foreignkey')
        batch_op.create_foreign_key('fk_bank_txn_rule', 'bank_rules', ['applied_rule_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    with op.batch_alter_table('bank_transactions', schema=None) as batch_op:
        batch_op.drop_constraint('fk_bank_txn_billable_cust', type_='foreignkey')
        batch_op.drop_constraint('fk_bank_txn_rule', type_='foreignkey')
        batch_op.create_foreign_key('fk_bank_txn_rule', 'bank_rules', ['applied_rule_id'], ['id'])
        batch_op.drop_column('billable_customer_id')
