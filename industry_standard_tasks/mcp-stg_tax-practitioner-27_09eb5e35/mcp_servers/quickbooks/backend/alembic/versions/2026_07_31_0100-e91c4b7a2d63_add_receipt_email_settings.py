"""Add receipt-email intake settings to companies

Revision ID: e91c4b7a2d63
Revises: a7d3f1c9b204
Create Date: 2026-07-31 01:00:00

Backs the "Manage email settings" dialog on Receipts (FR-027): the forwarding
address prefix, whether anyone may forward, and the blocked-sender list.

The default prefix is a synthetic token — not copied from any real company —
and the address domain used by the UI is example.com, so nothing here can
resolve to a real mailbox.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e91c4b7a2d63'
down_revision: Union[str, None] = 'a7d3f1c9b204'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DEFAULT_PREFIX = "b41f7c02de5840a1b7d9e6c3f2a85d70"


def upgrade() -> None:
    with op.batch_alter_table('companies', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('receipt_email_prefix', sa.String(length=64), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                'receipt_email_allow_everyone',
                sa.Boolean(),
                nullable=False,
                server_default='1',
            )
        )
        batch_op.add_column(
            sa.Column(
                'receipt_blocked_senders',
                sa.JSON(),
                nullable=False,
                server_default='[]',
            )
        )

    op.execute(
        sa.text(
            "UPDATE companies SET receipt_email_prefix = :prefix "
            "WHERE receipt_email_prefix IS NULL"
        ).bindparams(prefix=DEFAULT_PREFIX)
    )


def downgrade() -> None:
    with op.batch_alter_table('companies', schema=None) as batch_op:
        batch_op.drop_column('receipt_blocked_senders')
        batch_op.drop_column('receipt_email_allow_everyone')
        batch_op.drop_column('receipt_email_prefix')
