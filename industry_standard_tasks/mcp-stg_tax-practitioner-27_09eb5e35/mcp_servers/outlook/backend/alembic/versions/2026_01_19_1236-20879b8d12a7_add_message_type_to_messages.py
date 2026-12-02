"""add_message_type_to_messages

Revision ID: 20879b8d12a7
Revises: 60ca2fab7975
Create Date: 2026-01-19 12:36:41.368807

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '20879b8d12a7'
down_revision: Union[str, None] = '60ca2fab7975'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Check if column already exists before adding it (idempotent)
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = [col['name'] for col in inspector.get_columns('messages')]
    
    if 'message_type' not in columns:
        with op.batch_alter_table('messages', schema=None) as batch_op:
            batch_op.add_column(sa.Column('message_type', sa.String(length=20), nullable=False, server_default='new'))


def downgrade() -> None:
    # Check if column exists before dropping it (idempotent)
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = [col['name'] for col in inspector.get_columns('messages')]
    
    if 'message_type' in columns:
        with op.batch_alter_table('messages', schema=None) as batch_op:
            batch_op.drop_column('message_type')

