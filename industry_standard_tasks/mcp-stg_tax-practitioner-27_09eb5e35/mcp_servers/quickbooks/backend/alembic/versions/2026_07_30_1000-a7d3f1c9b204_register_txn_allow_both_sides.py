"""allow both sides of an entry on register_transactions

A register entry has two sides: the account whose register the row sits on, and
the counter-account it posts against. ``UNIQUE(transaction_id)`` allowed only
one row per transaction, so the second side could never be stored and the
Balance Sheet could not balance.

The column stays indexed — every sync path looks a transaction's rows up by it —
but the index is no longer unique.

Revision ID: a7d3f1c9b204
Revises: c41d8b7e2a19
Create Date: 2026-07-30 10:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7d3f1c9b204"
down_revision: str | None = "c41d8b7e2a19"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "register_transactions"
UNIQUE_NAME = "uq_register_txn_transaction_id"
INDEX_NAME = "ix_register_transactions_transaction_id"


def upgrade() -> None:
    # SQLite cannot drop a table constraint in place, so the table is rebuilt.
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        batch_op.drop_constraint(UNIQUE_NAME, type_="unique")
    op.create_index(INDEX_NAME, TABLE, ["transaction_id"], unique=False)


def downgrade() -> None:
    # Only reversible while no transaction has both sides on file; the unique
    # constraint would otherwise reject the data.
    op.drop_index(INDEX_NAME, table_name=TABLE)
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        batch_op.create_unique_constraint(UNIQUE_NAME, ["transaction_id"])
