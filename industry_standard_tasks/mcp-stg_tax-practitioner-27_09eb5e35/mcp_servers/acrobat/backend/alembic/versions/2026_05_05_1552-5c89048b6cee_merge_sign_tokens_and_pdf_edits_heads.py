"""merge sign_tokens and pdf_edits heads

Revision ID: 5c89048b6cee
Revises: add_pdf_edits_001, add_sign_tokens_001
Create Date: 2026-05-05 15:52:18.442150

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5c89048b6cee'
down_revision: Union[str, None] = ('add_pdf_edits_001', 'add_sign_tokens_001')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

