"""add_status_privacy

Adds the status_privacy table backing WhatsApp's "Status privacy" screen:
the sharing mode plus the excluded / included contact-id selections.

Revision ID: add_status_privacy_001
Revises: add_status_muted_001
Create Date: 2026-06-09 13:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'add_status_privacy_001'
down_revision: Union[str, None] = 'add_status_muted_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'status_privacy',
        sa.Column('owner_user_id', sa.String(length=64), nullable=False),
        sa.Column('mode', sa.String(length=24), nullable=False, server_default='my_contacts'),
        sa.Column('excluded_contact_ids', sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column('included_contact_ids', sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.ForeignKeyConstraint(['owner_user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('owner_user_id'),
    )


def downgrade() -> None:
    op.drop_table('status_privacy')
