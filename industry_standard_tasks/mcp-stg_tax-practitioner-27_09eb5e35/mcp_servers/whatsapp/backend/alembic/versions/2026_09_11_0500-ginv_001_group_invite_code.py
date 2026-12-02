"""add invite_code to group_info

"Invite to group via link" on web.whatsapp.com opens a screen with the group's
group-invite link plus Send / Copy / Reset actions. The
clone had the button hard-disabled (ticket SCA-2664). Each group gets a stored
22-character code so the link is stable until an admin resets it.

Revision ID: ginv_001
Revises: mrt_001
Create Date: 2026-09-11 05:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ginv_001'
down_revision: Union[str, None] = 'mrt_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("group_info") as batch_op:
        batch_op.add_column(sa.Column("invite_code", sa.String(length=32), nullable=True))
    # Existing groups get a code straight away (hex is fine as a stand-in for
    # WhatsApp's base62 codes; new codes are minted by the API on demand).
    op.execute("UPDATE group_info SET invite_code = lower(hex(randomblob(11))) WHERE invite_code IS NULL")


def downgrade() -> None:
    with op.batch_alter_table("group_info") as batch_op:
        batch_op.drop_column("invite_code")
