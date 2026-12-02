"""add_mail_settings_tables

Revision ID: a1b2c3d4e5f6
Revises: 2b15a79e8613
Create Date: 2026-01-17 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '2b15a79e8613'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # === Mail Compose Settings ===
    op.create_table('mail_compose_settings',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('always_show_bcc', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('always_show_from', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('compose_format', sa.String(length=20), nullable=False, server_default='HTML'),
        sa.Column('selected_font', sa.String(length=100), nullable=False, server_default='Aptos'),
        sa.Column('selected_font_size', sa.String(length=10), nullable=False, server_default='12'),
        sa.Column('is_bold', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('is_italic', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('is_underline', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('font_color', sa.String(length=20), nullable=False, server_default='#000000'),
        sa.Column('paste_from_emails', sa.String(length=50), nullable=False, server_default='Keep source formatting'),
        sa.Column('paste_from_other_apps', sa.String(length=50), nullable=False, server_default='Merge formatting'),
        sa.Column('reply_option', sa.String(length=20), nullable=False, server_default='ReplyAll'),
        sa.Column('preview_links_in_email', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('undo_send_seconds', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('use_commas_as_separators', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('show_joyful_animations', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('edge_autofill_enabled', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('mail_compose_settings', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_mail_compose_settings_user_id'), ['user_id'], unique=True)

    # === Mail Junk Settings ===
    op.create_table('mail_junk_settings',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('junk_handling', sa.String(length=20), nullable=False, server_default='Standard'),
        sa.Column('block_attachments', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('trust_contacts', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('safe_senders', sa.Text(), nullable=False, server_default=''),
        sa.Column('blocked_senders', sa.Text(), nullable=False, server_default=''),
        sa.Column('safe_mailing_lists', sa.Text(), nullable=False, server_default=''),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('mail_junk_settings', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_mail_junk_settings_user_id'), ['user_id'], unique=True)

    # === Mail Message Handling ===
    op.create_table('mail_message_handling',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('empty_deleted_items', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('mark_as_read_option', sa.String(length=30), nullable=False, server_default='OnSelectionChange'),
        sa.Column('mark_as_read_delay', sa.Integer(), nullable=False, server_default='5'),
        sa.Column('keep_unread_in_filter', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('read_receipt_option', sa.String(length=30), nullable=False, server_default='DoNotAutomaticallySend'),
        sa.Column('show_shopping_links', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('confirm_actions', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('translation_option', sa.String(length=20), nullable=False, server_default='Suggest'),
        sa.Column('translate_to_language', sa.String(length=50), nullable=False, server_default='English'),
        sa.Column('excluded_languages', sa.Text(), nullable=False, server_default='Croatian,English'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('mail_message_handling', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_mail_message_handling_user_id'), ['user_id'], unique=True)

    # === Mail Settings (Quick Actions, Smart Suggestions, Attachments) ===
    op.create_table('mail_settings',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('quick_action_move_to_folder', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('quick_action_mark_read_unread', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('quick_action_flag', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('quick_action_pin', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('quick_action_archive', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('quick_action_delete', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('swipe_right', sa.String(length=30), nullable=False, server_default='markReadUnread'),
        sa.Column('swipe_left', sa.String(length=30), nullable=False, server_default='delete'),
        sa.Column('show_suggested_replies', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('warn_missing_attachment', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('mail_settings', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_mail_settings_user_id'), ['user_id'], unique=True)


def downgrade() -> None:
    # Drop tables in reverse order
    with op.batch_alter_table('mail_settings', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_mail_settings_user_id'))
    op.drop_table('mail_settings')

    with op.batch_alter_table('mail_message_handling', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_mail_message_handling_user_id'))
    op.drop_table('mail_message_handling')

    with op.batch_alter_table('mail_junk_settings', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_mail_junk_settings_user_id'))
    op.drop_table('mail_junk_settings')

    with op.batch_alter_table('mail_compose_settings', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_mail_compose_settings_user_id'))
    op.drop_table('mail_compose_settings')
