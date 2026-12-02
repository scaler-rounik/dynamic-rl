"""add_number_counters_table_and_credit_memo_unique_constraint

Revision ID: e2d4f758c568
Revises: 54e292af8694
Create Date: 2026-03-20 13:27:10.499072

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e2d4f758c568'
down_revision: Union[str, None] = '54e292af8694'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'number_counters',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('company_id', sa.Integer(), nullable=False),
        sa.Column('entity_type', sa.String(length=50), nullable=False),
        sa.Column('last_value', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'company_id', 'entity_type', name='uq_number_counters_company_entity'
        ),
    )
    with op.batch_alter_table('credit_memos', schema=None) as batch_op:
        batch_op.create_unique_constraint(
            'uq_credit_memos_company_cm_number',
            ['company_id', 'credit_memo_number'],
        )


def downgrade() -> None:
    with op.batch_alter_table('credit_memos', schema=None) as batch_op:
        batch_op.drop_constraint(
            'uq_credit_memos_company_cm_number', type_='unique'
        )

    op.drop_table('number_counters')

