"""Add section_order to user_preferences

Revision ID: e95d7c2a4816
Revises: d84a1c6f9b32
Create Date: 2026-08-04 02:00:00

The Customize app-menus dialog saved only which apps were pinned, so a dragged
order was lost on reload. This stores that order so the sidebar, the All apps
flyout and the homepage app bar all render it.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e95d7c2a4816'
down_revision: Union[str, None] = 'd84a1c6f9b32'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'user_preferences',
        sa.Column('section_order', sa.String(length=1000), nullable=False, server_default=''),
    )


def downgrade() -> None:
    op.drop_column('user_preferences', 'section_order')
