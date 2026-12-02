"""add_folders_and_file_folder_id

Revision ID: add_folders_001
Revises: add_agreement_templates_001
Create Date: 2026-05-05 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_folders_001'
down_revision: Union[str, None] = 'add_agreement_templates_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'folders',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('parent_id', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ['user_id'], ['users.id'],
            name=op.f('fk_folders_user_id_users'),
        ),
        sa.ForeignKeyConstraint(
            ['parent_id'], ['folders.id'],
            name=op.f('fk_folders_parent_id_folders'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_folders')),
    )
    with op.batch_alter_table('folders', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_folders_user_id'),
            ['user_id'], unique=False,
        )
        batch_op.create_index(
            batch_op.f('ix_folders_parent_id'),
            ['parent_id'], unique=False,
        )

    with op.batch_alter_table('uploaded_files', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('folder_id', sa.String(length=36), nullable=True)
        )
        batch_op.create_foreign_key(
            batch_op.f('fk_uploaded_files_folder_id_folders'),
            'folders',
            ['folder_id'], ['id'],
            ondelete='SET NULL',
        )
        batch_op.create_index(
            batch_op.f('ix_uploaded_files_folder_id'),
            ['folder_id'], unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table('uploaded_files', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_uploaded_files_folder_id'))
        batch_op.drop_constraint(
            batch_op.f('fk_uploaded_files_folder_id_folders'),
            type_='foreignkey',
        )
        batch_op.drop_column('folder_id')

    with op.batch_alter_table('folders', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_folders_parent_id'))
        batch_op.drop_index(batch_op.f('ix_folders_user_id'))
    op.drop_table('folders')
