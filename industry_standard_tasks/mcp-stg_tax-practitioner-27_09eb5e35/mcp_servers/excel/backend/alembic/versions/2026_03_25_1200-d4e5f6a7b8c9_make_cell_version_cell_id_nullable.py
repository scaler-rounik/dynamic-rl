"""make_cell_version_cell_id_nullable

Revision ID: d4e5f6a7b8c9
Revises: c67c9e6e03ed
Create Date: 2026-03-25 12:00:00.000000

Note: downgrade() deletes orphaned CellVersion rows (cell_id IS NULL) before
restoring the NOT NULL constraint. This is lossy but necessary for rollback
since those rows cannot satisfy the constraint.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4e5f6a7b8c9'
down_revision: Union[str, None] = 'c67c9e6e03ed'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Naming convention so batch mode can find unnamed constraints in SQLite
_naming = {
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def upgrade() -> None:
    # Use batch mode with naming convention for SQLite ALTER TABLE support.
    # SQLite does not support ALTER COLUMN, so batch mode recreates the table.
    with op.batch_alter_table(
        'cell_versions',
        naming_convention=_naming,
    ) as batch_op:
        batch_op.alter_column(
            'cell_id',
            existing_type=sa.Integer(),
            nullable=True,
        )
        # Recreate FK with SET NULL instead of CASCADE
        batch_op.drop_constraint(
            'fk_cell_versions_cell_id_cells', type_='foreignkey',
        )
        batch_op.create_foreign_key(
            'fk_cell_versions_cell_id_cells',
            'cells',
            ['cell_id'],
            ['id'],
            ondelete='SET NULL',
        )


def downgrade() -> None:
    # Remove orphaned CellVersion records that would violate NOT NULL constraint
    op.execute("DELETE FROM cell_versions WHERE cell_id IS NULL")

    with op.batch_alter_table(
        'cell_versions',
        naming_convention=_naming,
    ) as batch_op:
        batch_op.drop_constraint(
            'fk_cell_versions_cell_id_cells', type_='foreignkey',
        )
        batch_op.create_foreign_key(
            'fk_cell_versions_cell_id_cells',
            'cells',
            ['cell_id'],
            ['id'],
            ondelete='CASCADE',
        )
        batch_op.alter_column(
            'cell_id',
            existing_type=sa.Integer(),
            nullable=False,
        )
