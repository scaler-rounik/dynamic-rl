"""merge_nvf_and_meeting_templates

Revision ID: merge_nvf_and_templates_001
Revises: add_participant_nvf_status_001, seed_system_meeting_templates_001
Create Date: 2026-05-07 18:00:00.000000

"""
from typing import Sequence, Union

revision: str = "merge_nvf_and_templates_001"
down_revision: Union[str, Sequence[str], None] = (
    "add_participant_nvf_status_001",
    "seed_system_meeting_templates_001",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
