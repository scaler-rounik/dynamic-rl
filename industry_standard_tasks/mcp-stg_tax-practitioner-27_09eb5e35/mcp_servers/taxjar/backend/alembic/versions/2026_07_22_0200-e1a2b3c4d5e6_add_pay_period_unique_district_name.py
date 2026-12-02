"""add unique (district_id, name) on pay_period

Enforces one filing period per (district, month) so the on-demand future-period
extension can insert conflict-safely (INSERT ... ON CONFLICT DO NOTHING) instead
of duplicating rows under concurrent requests.

Revision ID: e1a2b3c4d5e6
Revises: bd59f723d135
Create Date: 2026-07-22 02:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "e1a2b3c4d5e6"
down_revision: Union[str, None] = "bd59f723d135"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("pay_period", schema=None) as batch_op:
        batch_op.create_unique_constraint(
            "uq_pay_period_district_name", ["district_id", "name"]
        )


def downgrade() -> None:
    with op.batch_alter_table("pay_period", schema=None) as batch_op:
        batch_op.drop_constraint("uq_pay_period_district_name", type_="unique")
