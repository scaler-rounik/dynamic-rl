"""add meeting host tools

Revision ID: add_meeting_host_tools_001
Revises: a697ac9583fb
Create Date: 2026-05-07 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_meeting_host_tools_001"
down_revision: Union[str, None] = "a697ac9583fb"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "meetings",
        sa.Column(
            "host_tools_lock_meeting",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "meetings",
        sa.Column(
            "host_tools_waiting_room",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "meetings",
        sa.Column(
            "host_tools_hide_profile_pictures",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "meetings",
        sa.Column(
            "host_tools_allow_share_screen",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
    )
    op.add_column(
        "meetings",
        sa.Column(
            "host_tools_allow_chat",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "meetings",
        sa.Column(
            "host_tools_allow_rename",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "meetings",
        sa.Column(
            "host_tools_allow_unmute",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "meetings",
        sa.Column(
            "host_tools_allow_start_video",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "meetings",
        sa.Column(
            "host_tools_allow_share_whiteboards",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "meetings",
        sa.Column(
            "host_tools_allow_request_cloud_recording",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
    )


def downgrade() -> None:
    op.drop_column("meetings", "host_tools_allow_request_cloud_recording")
    op.drop_column("meetings", "host_tools_allow_share_whiteboards")
    op.drop_column("meetings", "host_tools_allow_start_video")
    op.drop_column("meetings", "host_tools_allow_unmute")
    op.drop_column("meetings", "host_tools_allow_rename")
    op.drop_column("meetings", "host_tools_allow_chat")
    op.drop_column("meetings", "host_tools_allow_share_screen")
    op.drop_column("meetings", "host_tools_hide_profile_pictures")
    op.drop_column("meetings", "host_tools_waiting_room")
    op.drop_column("meetings", "host_tools_lock_meeting")
