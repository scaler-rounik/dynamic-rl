"""add_public_address_to_company

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-03-15 11:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5f6a7b8c9d0'
down_revision: Union[str, None] = 'd4e5f6a7b8c9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('companies', sa.Column('public_address_line', sa.String(255), nullable=True))
    op.add_column('companies', sa.Column('public_city', sa.String(100), nullable=True))
    op.add_column('companies', sa.Column('public_state', sa.String(50), nullable=True))
    op.add_column('companies', sa.Column('public_zip_code', sa.String(20), nullable=True))


def downgrade() -> None:
    op.drop_column('companies', 'public_zip_code')
    op.drop_column('companies', 'public_state')
    op.drop_column('companies', 'public_city')
    op.drop_column('companies', 'public_address_line')
