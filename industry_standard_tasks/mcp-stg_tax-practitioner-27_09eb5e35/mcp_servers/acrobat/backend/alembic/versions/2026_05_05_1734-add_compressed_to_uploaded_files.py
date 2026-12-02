"""add_compressed_to_uploaded_files

Revision ID: add_compressed_001
Revises: add_pdf_edits_001
Create Date: 2026-05-05 17:34:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_compressed_001'
down_revision: Union[str, None] = 'add_shared_with_me_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'uploaded_files',
        sa.Column(
            'compressed',
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column('uploaded_files', 'compressed')
