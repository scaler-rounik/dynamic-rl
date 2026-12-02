"""merge pdf_layout_cache and value_to_agreement_fields heads

Revision ID: 96262193e8c4
Revises: add_pdf_layout_cache_001, add_value_to_agreement_fields_001
Create Date: 2026-05-08 08:52:38.356149

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '96262193e8c4'
down_revision: Union[str, None] = ('add_pdf_layout_cache_001', 'add_value_to_agreement_fields_001')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

