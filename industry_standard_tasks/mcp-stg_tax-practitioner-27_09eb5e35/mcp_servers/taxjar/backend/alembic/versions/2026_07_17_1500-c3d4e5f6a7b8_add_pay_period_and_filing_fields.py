"""Add pay_period table and Filing History form fields

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-07-17 15:00:00.000000

Adds the ``pay_period`` table (named filing periods offered on the
Record-a-filing form) and extends ``filing`` with the fields the form captures:
``district_id``, ``pay_period_id``, ``due_by``, ``description``, and
``close_period``. Also widens ``filing.tax_period`` from 7 to 64 chars so it can
hold display names like "Fiscal Year 2025-2026".
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'pay_period',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('district_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=64), nullable=False),
        sa.Column('due_by', sa.Date(), nullable=False),
        sa.Column('completed', sa.Boolean(), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('pay_period', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_pay_period_district_id'), ['district_id'], unique=False
        )

    with op.batch_alter_table('filing', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('district_id', sa.Integer(), nullable=False, server_default='0')
        )
        batch_op.add_column(sa.Column('pay_period_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('due_by', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('description', sa.String(length=1024), nullable=True))
        batch_op.add_column(
            sa.Column('close_period', sa.Boolean(), nullable=False, server_default=sa.true())
        )
        batch_op.alter_column(
            'tax_period',
            existing_type=sa.String(length=7),
            type_=sa.String(length=64),
            existing_nullable=False,
        )
        batch_op.create_index(
            batch_op.f('ix_filing_district_id'), ['district_id'], unique=False
        )
        batch_op.create_index(
            batch_op.f('ix_filing_pay_period_id'), ['pay_period_id'], unique=False
        )
        batch_op.create_foreign_key(
            'fk_filing_pay_period_id', 'pay_period', ['pay_period_id'], ['id']
        )


def downgrade() -> None:
    with op.batch_alter_table('filing', schema=None) as batch_op:
        batch_op.drop_constraint('fk_filing_pay_period_id', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_filing_pay_period_id'))
        batch_op.drop_index(batch_op.f('ix_filing_district_id'))
        batch_op.alter_column(
            'tax_period',
            existing_type=sa.String(length=64),
            type_=sa.String(length=7),
            existing_nullable=False,
        )
        batch_op.drop_column('close_period')
        batch_op.drop_column('description')
        batch_op.drop_column('due_by')
        batch_op.drop_column('pay_period_id')
        batch_op.drop_column('district_id')

    with op.batch_alter_table('pay_period', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_pay_period_district_id'))
    op.drop_table('pay_period')
