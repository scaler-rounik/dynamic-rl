"""add link_preview_disabled to messages

web.whatsapp.com lets you dismiss the link-preview card above the composer
before sending; the sent message then renders with no card at all. The clone
derives previews from the message text, so the dismissal has to be stored per
message.

Revision ID: lpd_001
Revises: cov_001
Create Date: 2026-09-15 02:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'lpd_001'
down_revision: Union[str, None] = 'cov_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("messages") as batch_op:
        batch_op.add_column(
            sa.Column(
                "link_preview_disabled",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("messages") as batch_op:
        batch_op.drop_column("link_preview_disabled")
