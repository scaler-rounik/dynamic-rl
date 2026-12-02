"""add coverage_radius_miles to business_profiles

"Coverage area" under Business information on web.whatsapp.com is a dropdown
(Exact location, < 1 MI, 5 MI, 10 MI, 20 MI, 30 MI, 50 MI, 100+ MI). The clone
rendered it greyed out with no backing field (ticket WA-004). NULL keeps the
default "Exact location".

Revision ID: cov_001
Revises: ginv_001
Create Date: 2026-09-15 01:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'cov_001'
down_revision: Union[str, None] = 'ginv_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("business_profiles") as batch_op:
        batch_op.add_column(sa.Column("coverage_radius_miles", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("business_profiles") as batch_op:
        batch_op.drop_column("coverage_radius_miles")
