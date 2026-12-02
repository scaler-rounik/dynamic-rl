"""add employee extended fields

Revision ID: 9fc51b47c5ab
Revises: 27712784b6fa
Create Date: 2026-03-30 16:41:39.368256

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9fc51b47c5ab'
down_revision: Union[str, None] = '27712784b6fa'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('employees', schema=None) as batch_op:
        batch_op.add_column(sa.Column('preferred_first_name', sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column('title', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('home_phone', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('work_phone', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('mobile_phone', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('address', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('city', sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column('state', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('zip_code', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('mailing_address_same', sa.Boolean(), server_default='1', nullable=False))
        batch_op.add_column(sa.Column('mailing_address', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('mailing_city', sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column('mailing_state', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('mailing_zip', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('birth_date', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('gender', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('ssn', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('termination_date', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('manager', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('department', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('job_title', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('employee_id_number', sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column('name_to_print_on_checks', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('billing_rate', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('billable_by_default', sa.Boolean(), server_default='0', nullable=False))


def downgrade() -> None:
    with op.batch_alter_table('employees', schema=None) as batch_op:
        batch_op.drop_column('billable_by_default')
        batch_op.drop_column('billing_rate')
        batch_op.drop_column('name_to_print_on_checks')
        batch_op.drop_column('employee_id_number')
        batch_op.drop_column('job_title')
        batch_op.drop_column('department')
        batch_op.drop_column('manager')
        batch_op.drop_column('termination_date')
        batch_op.drop_column('ssn')
        batch_op.drop_column('gender')
        batch_op.drop_column('birth_date')
        batch_op.drop_column('mailing_zip')
        batch_op.drop_column('mailing_state')
        batch_op.drop_column('mailing_city')
        batch_op.drop_column('mailing_address')
        batch_op.drop_column('mailing_address_same')
        batch_op.drop_column('zip_code')
        batch_op.drop_column('state')
        batch_op.drop_column('city')
        batch_op.drop_column('address')
        batch_op.drop_column('mobile_phone')
        batch_op.drop_column('work_phone')
        batch_op.drop_column('home_phone')
        batch_op.drop_column('title')
        batch_op.drop_column('preferred_first_name')
