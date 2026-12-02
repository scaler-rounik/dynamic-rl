"""add country_iso column to contacts

The Edit-contact form lets the user pick a country (e.g. United States) but
the backend only stored the resulting E.164 phone (``+1…``). On re-open the
frontend's ``matchCountry()`` walked the alphabetical COUNTRIES list and
returned the first dial-prefix match — so every +1 contact came back as
Canada. We now persist the 2-letter ISO so the picker round-trips exactly.

Nullable: legacy rows have no recorded selection and fall back to the
phone-prefix heuristic on the client.

Revision ID: 2cd1c2d81c43
Revises: caimsg_001
Create Date: 2026-06-22 19:21:19.888775

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2cd1c2d81c43'
down_revision: Union[str, None] = 'caimsg_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "contacts",
        sa.Column("country_iso", sa.String(length=2), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("contacts", "country_iso")

