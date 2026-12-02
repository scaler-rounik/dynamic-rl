"""add_bank_rules_table

Revision ID: f3a0fc595d6b
Revises: 0bf7f81a3694
Create Date: 2026-03-24 10:37:47.079720

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f3a0fc595d6b'
down_revision: Union[str, None] = '1262125fcce1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('bank_rules',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('priority', sa.Integer(), nullable=False),
    sa.Column('money_direction', sa.String(length=20), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=True),
    sa.Column('match_logic', sa.String(length=10), nullable=False),
    sa.Column('conditions', sa.Text(), nullable=False),
    sa.Column('transaction_type', sa.String(length=50), nullable=True),
    sa.Column('category', sa.String(length=255), nullable=True),
    sa.Column('category_account_id', sa.Integer(), nullable=True),
    sa.Column('payee_name', sa.String(length=255), nullable=True),
    sa.Column('payee_id', sa.Integer(), nullable=True),
    sa.Column('product_service', sa.String(length=255), nullable=True),
    sa.Column('auto_add', sa.Boolean(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('updated_at', sa.DateTime(), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_bank_rules_account_id'),
    sa.ForeignKeyConstraint(['company_id'], ['companies.id'], name='fk_bank_rules_company_id'),
    sa.PrimaryKeyConstraint('id')
    )


def downgrade() -> None:
    op.drop_table('bank_rules')
