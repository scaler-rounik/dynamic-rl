"""add_signatures

Revision ID: add_signatures_001
Revises: add_recent_path_001
Create Date: 2026-05-04 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_signatures_001'
down_revision: Union[str, None] = 'add_recent_path_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'signatures',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=64), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('source', sa.String(length=16), nullable=False),
        sa.Column('text', sa.String(length=255), nullable=True),
        sa.Column('font_family', sa.String(length=64), nullable=True),
        sa.Column('image_data', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ['user_id'], ['users.id'],
            name=op.f('fk_signatures_user_id_users'),
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_signatures')),
    )
    with op.batch_alter_table('signatures', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_signatures_user_id'),
            ['user_id'], unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table('signatures', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_signatures_user_id'))
    op.drop_table('signatures')
