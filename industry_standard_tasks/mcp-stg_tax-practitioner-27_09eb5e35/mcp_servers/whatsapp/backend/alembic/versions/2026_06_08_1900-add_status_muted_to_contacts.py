"""add_status_muted_to_contacts

Adds contacts.status_muted so a contact's status updates can be muted and
surfaced under the "Hidden" section of the Status panel.

Revision ID: add_status_muted_001
Revises: add_whatsapp_tables_001
Create Date: 2026-06-08 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_status_muted_001'
down_revision: Union[str, None] = 'add_whatsapp_tables_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('contacts', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                'status_muted',
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.create_index(
            batch_op.f('ix_contacts_status_muted'), ['status_muted'], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table('contacts', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_contacts_status_muted'))
        batch_op.drop_column('status_muted')
