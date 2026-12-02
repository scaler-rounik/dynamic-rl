"""add_transaction_id_to_register_transactions

Revision ID: 31eaba0bf261
Revises: 9b248243bb26
Create Date: 2026-03-18 10:53:20.880165

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '31eaba0bf261'
down_revision: Union[str, None] = '9b248243bb26'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Step 1: Add the column (nullable, no constraints yet)
    with op.batch_alter_table('register_transactions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('transaction_id', sa.Integer(), nullable=True))

    # Step 2: Backfill transaction_id for existing rows by matching on
    # company_id, account_id, txn_type, txn_date, and ref_no/txn_number
    op.execute(
        """
        UPDATE register_transactions
        SET transaction_id = (
            SELECT t.id
            FROM transactions t
            WHERE t.company_id = register_transactions.company_id
              AND t.account_id = register_transactions.account_id
              AND t.txn_type = register_transactions.txn_type
              AND t.txn_date = register_transactions.txn_date
              AND (
                  t.txn_number = register_transactions.ref_no
                  OR (t.txn_number IS NULL AND register_transactions.ref_no IS NULL)
              )
            LIMIT 1
        )
        WHERE register_transactions.transaction_id IS NULL
        """
    )

    # Step 3: Now add unique constraint and foreign key
    with op.batch_alter_table('register_transactions', schema=None) as batch_op:
        batch_op.create_unique_constraint('uq_register_txn_transaction_id', ['transaction_id'])
        batch_op.create_foreign_key('fk_register_txn_transaction_id', 'transactions', ['transaction_id'], ['id'])


def downgrade() -> None:
    with op.batch_alter_table('register_transactions', schema=None) as batch_op:
        batch_op.drop_constraint('fk_register_txn_transaction_id', type_='foreignkey')
        batch_op.drop_constraint('uq_register_txn_transaction_id', type_='unique')
        batch_op.drop_column('transaction_id')
