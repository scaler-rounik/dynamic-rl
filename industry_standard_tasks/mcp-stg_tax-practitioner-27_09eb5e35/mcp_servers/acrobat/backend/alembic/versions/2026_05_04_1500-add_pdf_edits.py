"""add_pdf_edits

Revision ID: add_pdf_edits_001
Revises: add_signatures_001
Create Date: 2026-05-04 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_pdf_edits_001'
down_revision: Union[str, None] = 'add_signatures_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'pdf_edits',
        sa.Column('file_id', sa.String(length=36), nullable=False),
        sa.Column('payload', sa.Text(), nullable=False, server_default='{}'),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ['file_id'], ['uploaded_files.id'],
            name=op.f('fk_pdf_edits_file_id_uploaded_files'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('file_id', name=op.f('pk_pdf_edits')),
    )


def downgrade() -> None:
    op.drop_table('pdf_edits')
