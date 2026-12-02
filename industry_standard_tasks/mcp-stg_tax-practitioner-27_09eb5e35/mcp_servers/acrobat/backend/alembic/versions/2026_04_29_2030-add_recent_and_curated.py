"""add_recent_items_and_curated_spaces

Revision ID: add_recent_001
Revises: add_agreements_001
Create Date: 2026-04-29 20:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_recent_001'
down_revision: Union[str, None] = 'add_agreements_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'recent_items',
        sa.Column('id', sa.String(length=64), nullable=False),
        sa.Column('user_id', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=512), nullable=False),
        sa.Column('kind', sa.String(length=32), nullable=False),
        sa.Column('sharing', sa.String(length=64), nullable=False),
        sa.Column('size_bytes', sa.BigInteger(), nullable=True),
        sa.Column('opened_at', sa.DateTime(), nullable=False),
        sa.Column('starred', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ['user_id'], ['users.id'],
            name=op.f('fk_recent_items_user_id_users'),
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_recent_items')),
    )
    with op.batch_alter_table('recent_items', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_recent_items_user_id'),
            ['user_id'], unique=False,
        )

    op.create_table(
        'curated_spaces',
        sa.Column('id', sa.String(length=64), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('description', sa.String(length=512), nullable=False),
        sa.Column('cover_image', sa.String(length=512), nullable=False),
        sa.Column('file_count', sa.Integer(), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_curated_spaces')),
    )


def downgrade() -> None:
    op.drop_table('curated_spaces')
    with op.batch_alter_table('recent_items', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_recent_items_user_id'))
    op.drop_table('recent_items')
