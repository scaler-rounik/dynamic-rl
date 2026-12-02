"""Add vehicles and mileage_entries tables

Revision ID: c73f2a9b5e41
Revises: b62e9f1d4a08
Create Date: 2026-08-03 01:00:00

Backs the Mileage screen (FR-050). `mileage_entries` mirrors the column set
already documented in database_schema.sql; `vehicles` gives its vehicle_id a
real target so the Vehicles tab has something to list.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c73f2a9b5e41'
down_revision: Union[str, None] = 'b62e9f1d4a08'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'vehicles',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('company_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('year', sa.String(length=10), nullable=True),
        sa.Column('make', sa.String(length=100), nullable=True),
        sa.Column('model', sa.String(length=100), nullable=True),
        sa.Column('ownership', sa.String(length=20), nullable=False, server_default='Owned'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column(
            'created_at',
            sa.DateTime(),
            server_default=sa.text('(CURRENT_TIMESTAMP)'),
            nullable=False,
        ),
        sa.Column(
            'updated_at',
            sa.DateTime(),
            server_default=sa.text('(CURRENT_TIMESTAMP)'),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(['company_id'], ['companies.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'mileage_entries',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('company_id', sa.Integer(), nullable=False),
        sa.Column('employee_id', sa.Integer(), nullable=True),
        sa.Column('trip_date', sa.String(length=20), nullable=False),
        sa.Column('distance', sa.Float(), nullable=False),
        sa.Column('rate', sa.Float(), nullable=True),
        sa.Column('amount', sa.Float(), nullable=True),
        sa.Column('purpose', sa.String(length=20), nullable=False, server_default='business'),
        sa.Column('from_location', sa.String(length=255), nullable=True),
        sa.Column('to_location', sa.String(length=255), nullable=True),
        sa.Column('description', sa.String(length=500), nullable=True),
        sa.Column('vehicle_id', sa.Integer(), nullable=True),
        sa.Column('is_round_trip', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='reviewed'),
        sa.Column(
            'created_at',
            sa.DateTime(),
            server_default=sa.text('(CURRENT_TIMESTAMP)'),
            nullable=False,
        ),
        sa.Column(
            'updated_at',
            sa.DateTime(),
            server_default=sa.text('(CURRENT_TIMESTAMP)'),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(['company_id'], ['companies.id'], ),
        sa.ForeignKeyConstraint(['employee_id'], ['employees.id'], ),
        sa.ForeignKeyConstraint(['vehicle_id'], ['vehicles.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('mileage_entries', schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f('ix_mileage_entries_trip_date'), ['trip_date'], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table('mileage_entries', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_mileage_entries_trip_date'))
    op.drop_table('mileage_entries')
    op.drop_table('vehicles')
