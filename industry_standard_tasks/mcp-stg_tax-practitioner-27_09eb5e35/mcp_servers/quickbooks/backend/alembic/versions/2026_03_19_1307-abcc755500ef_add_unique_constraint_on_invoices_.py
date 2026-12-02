"""Add unique constraint on invoices company_id invoice_number

Revision ID: abcc755500ef
Revises: 5f8bfe7b40be
Create Date: 2026-03-19 13:07:29.635942

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'abcc755500ef'
down_revision: Union[str, None] = '5f8bfe7b40be'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('invoices', schema=None) as batch_op:
        batch_op.create_unique_constraint(
            'uq_invoices_company_invoice_number', ['company_id', 'invoice_number']
        )


def downgrade() -> None:
    with op.batch_alter_table('invoices', schema=None) as batch_op:
        batch_op.drop_constraint('uq_invoices_company_invoice_number', type_='unique')
