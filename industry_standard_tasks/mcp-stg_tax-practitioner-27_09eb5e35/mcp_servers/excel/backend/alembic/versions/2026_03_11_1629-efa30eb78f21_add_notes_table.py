"""add_notes_table

Revision ID: efa30eb78f21
Revises: 5899936d3ddd
Create Date: 2026-03-11 16:29:02.638308

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'efa30eb78f21'
down_revision: Union[str, None] = '5899936d3ddd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('notes',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('workbook_id', sa.String(length=36), nullable=False),
    sa.Column('sheet_id', sa.String(length=36), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('row', sa.Integer(), nullable=False),
    sa.Column('col', sa.Integer(), nullable=False),
    sa.Column('cell_ref', sa.String(length=64), nullable=True),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['sheet_id'], ['sheets.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['workbook_id'], ['workbooks.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('notes', schema=None) as batch_op:
        batch_op.create_index('idx_notes_cell', ['sheet_id', 'row', 'col'], unique=True)
        batch_op.create_index('idx_notes_sheet', ['sheet_id'], unique=False)
        batch_op.create_index('idx_notes_user', ['user_id'], unique=False)
        batch_op.create_index('idx_notes_workbook', ['workbook_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('notes', schema=None) as batch_op:
        batch_op.drop_index('idx_notes_workbook')
        batch_op.drop_index('idx_notes_user')
        batch_op.drop_index('idx_notes_sheet')
        batch_op.drop_index('idx_notes_cell')

    op.drop_table('notes')
