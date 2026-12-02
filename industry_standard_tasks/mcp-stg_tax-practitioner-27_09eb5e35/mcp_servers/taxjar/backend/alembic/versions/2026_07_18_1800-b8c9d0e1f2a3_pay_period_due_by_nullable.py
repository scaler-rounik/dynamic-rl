"""Make pay_period.due_by nullable (fiscal/annual periods have no due date)

Revision ID: b8c9d0e1f2a3
Revises: 35bf49ec4470
Create Date: 2026-07-18 18:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'b8c9d0e1f2a3'
down_revision: Union[str, None] = '35bf49ec4470'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('pay_period') as batch_op:
        batch_op.alter_column('due_by', existing_type=sa.Date(), nullable=True)


def downgrade() -> None:
    with op.batch_alter_table('pay_period') as batch_op:
        batch_op.alter_column('due_by', existing_type=sa.Date(), nullable=False)
