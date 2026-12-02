"""add_zoom_schema

Revision ID: add_zoom_schema_001
Revises: add_db_changelog_001
Create Date: 2026-04-27 19:00:00.000000

Creates the full Zoom platform schema: users, settings, meetings, recordings,
summaries, workspace surfaces (whiteboards/notes/clips/ai-docs/tasks), home
feeds, and the audit log. Tables are created in dependency order so foreign
keys resolve cleanly under SQLite.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "add_zoom_schema_001"
down_revision: Union[str, None] = "add_db_changelog_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ---------- users ----------
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("display_name", sa.String(255), nullable=False),
        sa.Column("first_name", sa.String(255)),
        sa.Column("last_name", sa.String(255)),
        sa.Column("avatar_url", sa.String(1024)),
        sa.Column("avatar_initials_color", sa.String(16)),
        sa.Column("phone", sa.String(64)),
        sa.Column("phone_country_code", sa.String(8)),
        sa.Column("department", sa.String(255)),
        sa.Column("job_title", sa.String(255)),
        sa.Column("location", sa.String(255)),
        sa.Column("language", sa.String(16), nullable=False, server_default="en"),
        sa.Column("time_zone", sa.String(64), nullable=False, server_default="Asia/Calcutta"),
        sa.Column("date_format", sa.String(32), nullable=False, server_default="mm/dd/yyyy"),
        sa.Column("time_format", sa.String(8), nullable=False, server_default="12h"),
        sa.Column(
            "plan_type", sa.String(64), nullable=False, server_default="workplace_basic"
        ),
        sa.Column("plan_label", sa.String(64)),
        sa.Column("pmi", sa.String(16), nullable=False, unique=True),
        sa.Column("pmi_passcode", sa.String(32)),
        sa.Column("pmi_use_for_instant", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("host_key", sa.String(16)),
        sa.Column("sign_in_email", sa.String(255)),
        sa.Column("is_account_owner", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("deleted_at", sa.DateTime()),
    )
    op.create_index("ix_users_email", "users", ["email"])
    op.create_index("ix_users_pmi", "users", ["pmi"])

    # ---------- user_linked_accounts ----------
    op.create_table(
        "user_linked_accounts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("external_id", sa.String(255)),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.UniqueConstraint("user_id", "provider", name="uq_user_linked_provider"),
    )

    # ---------- user_licenses ----------
    op.create_table(
        "user_licenses",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("product", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("capacity", sa.String(255)),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.UniqueConstraint("user_id", "product", name="uq_user_license_product"),
    )

    # ---------- user_sessions ----------
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("device_name", sa.String(128)),
        sa.Column("device_version", sa.String(64)),
        sa.Column("os", sa.String(64)),
        sa.Column("last_login_location", sa.String(255)),
        sa.Column("last_login_at", sa.DateTime()),
        sa.Column("is_current", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])

    # ---------- user_settings ----------
    op.create_table(
        "user_settings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("schedule_meeting_json", sa.Text()),
        sa.Column("in_meeting_basic_json", sa.Text()),
        sa.Column("in_meeting_advanced_json", sa.Text()),
        sa.Column("email_notification_json", sa.Text()),
        sa.Column("other_meeting_json", sa.Text()),
        sa.Column("recording_json", sa.Text()),
        sa.Column("ai_companion_json", sa.Text()),
        sa.Column("whiteboard_json", sa.Text()),
        sa.Column("notes_json", sa.Text()),
        sa.Column("clips_json", sa.Text()),
        sa.Column("audio_conferencing_json", sa.Text()),
        sa.Column("mail_calendar_json", sa.Text()),
        sa.Column("general_json", sa.Text()),
        sa.Column("zoom_apps_json", sa.Text()),
        sa.Column("ai_docs_json", sa.Text()),
        sa.Column("tasks_json", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )

    # ---------- personal_devices ----------
    op.create_table(
        "personal_devices",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(128)),
        sa.Column("device_type", sa.String(32)),
        sa.Column("os", sa.String(64)),
        sa.Column("version", sa.String(64)),
        sa.Column("last_seen_at", sa.DateTime()),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )
    op.create_index("ix_personal_devices_user_id", "personal_devices", ["user_id"])

    # ---------- personal_contacts ----------
    op.create_table(
        "personal_contacts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("contact_email", sa.String(255)),
        sa.Column("contact_name", sa.String(255)),
        sa.Column("contact_phone", sa.String(64)),
        sa.Column("source", sa.String(32)),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )
    op.create_index("ix_personal_contacts_user_id", "personal_contacts", ["user_id"])

    # ---------- calendar_integrations ----------
    op.create_table(
        "calendar_integrations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("account_email", sa.String(255)),
        sa.Column("is_connected", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("bidirectional_sync", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("show_invited_meetings", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("hide_external_invites", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("auth_expires_at", sa.DateTime()),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )
    op.create_index(
        "ix_calendar_integrations_user_id", "calendar_integrations", ["user_id"]
    )

    # ---------- meeting_templates ----------
    op.create_table(
        "meeting_templates",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("settings_json", sa.Text(), nullable=False),
        sa.Column("is_system", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("deleted_at", sa.DateTime()),
    )
    op.create_index("ix_meeting_templates_user_id", "meeting_templates", ["user_id"])

    # ---------- meetings ----------
    op.create_table(
        "meetings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("meeting_id", sa.String(16), nullable=False, unique=True),
        sa.Column(
            "host_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("topic", sa.String(255), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="waiting"),
        sa.Column("start_time", sa.DateTime()),
        sa.Column("duration_minutes", sa.Integer(), nullable=False, server_default="40"),
        sa.Column("time_zone", sa.String(64)),
        sa.Column("is_recurring", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recurrence_rule", sa.Text()),
        sa.Column("join_url", sa.String(1024)),
        sa.Column("invite_link", sa.String(1024)),
        sa.Column("passcode", sa.String(32)),
        sa.Column("encrypted_passcode", sa.String(255)),
        sa.Column("is_pmi", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("waiting_room", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("require_authentication", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("auto_recording", sa.String(16), nullable=False, server_default="none"),
        sa.Column("join_before_host", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("mute_upon_entry", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("approval_type", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("region_block", sa.Text()),
        sa.Column(
            "template_id",
            sa.Integer(),
            sa.ForeignKey("meeting_templates.id", ondelete="SET NULL"),
        ),
        sa.Column("whiteboard_id", sa.String(64)),
        sa.Column("meeting_chat_continuous", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("my_notes_share", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("host_video_on", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("participant_video_on", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("audio_options", sa.String(16), nullable=False, server_default="both"),
        sa.Column("ai_auto_start", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ai_auto_start_questions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ai_auto_start_summary", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "ai_summary_template",
            sa.String(64),
            nullable=False,
            server_default="general_template",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("deleted_at", sa.DateTime()),
    )
    op.create_index("ix_meetings_meeting_id", "meetings", ["meeting_id"])
    op.create_index("ix_meetings_host_id", "meetings", ["host_id"])
    op.create_index("ix_meetings_start_time", "meetings", ["start_time"])
    op.create_index("ix_meetings_status", "meetings", ["status"])
    op.create_index("ix_meetings_type", "meetings", ["type"])

    # ---------- meeting_invitees ----------
    op.create_table(
        "meeting_invitees",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("name", sa.String(255)),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
        ),
        sa.Column("response", sa.String(16), nullable=False, server_default="pending"),
        sa.Column(
            "invited_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.UniqueConstraint("meeting_id", "email", name="uq_meeting_invitee_email"),
    )
    op.create_index("ix_meeting_invitees_meeting_id", "meeting_invitees", ["meeting_id"])

    # ---------- meeting_alternative_hosts ----------
    op.create_table(
        "meeting_alternative_hosts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.UniqueConstraint("meeting_id", "user_id", name="uq_meeting_alternative_host"),
    )

    # ---------- meeting_participants ----------
    op.create_table(
        "meeting_participants",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
        ),
        sa.Column("display_name", sa.String(255), nullable=False),
        sa.Column("email", sa.String(255)),
        sa.Column("join_time", sa.DateTime()),
        sa.Column("leave_time", sa.DateTime()),
        sa.Column("duration_seconds", sa.Integer()),
        sa.Column("role", sa.String(16), nullable=False, server_default="attendee"),
        sa.Column("status", sa.String(16), nullable=False, server_default="in_meeting"),
    )
    op.create_index(
        "ix_meeting_participants_meeting_id", "meeting_participants", ["meeting_id"]
    )

    # ---------- meeting_registrants ----------
    op.create_table(
        "meeting_registrants",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("first_name", sa.String(255)),
        sa.Column("last_name", sa.String(255)),
        sa.Column("organization", sa.String(255)),
        sa.Column("custom_fields_json", sa.Text()),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column(
            "registered_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.UniqueConstraint(
            "meeting_id", "email", name="uq_meeting_registrant_meeting_email"
        ),
    )
    op.create_index("ix_meeting_registrants_meeting_id", "meeting_registrants", ["meeting_id"])

    # ---------- meeting_attachments ----------
    op.create_table(
        "meeting_attachments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("file_size", sa.Integer()),
        sa.Column("file_type", sa.String(64)),
        sa.Column("file_url", sa.String(1024)),
        sa.Column(
            "uploaded_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "uploaded_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )
    op.create_index(
        "ix_meeting_attachments_meeting_id", "meeting_attachments", ["meeting_id"]
    )

    # ---------- meeting_interpretation ----------
    op.create_table(
        "meeting_interpretation",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("interpreter_email", sa.String(255), nullable=False),
        sa.Column("languages_json", sa.Text()),
        sa.Column("is_sign_language", sa.Integer(), nullable=False, server_default="0"),
    )

    # ---------- meeting_polls ----------
    op.create_table(
        "meeting_polls",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("questions_json", sa.Text(), nullable=False),
        sa.Column("anonymous", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )

    # ---------- meeting_qa ----------
    op.create_table(
        "meeting_qa",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("enabled", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("allow_anonymous", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "allow_attendee_view", sa.String(16), nullable=False, server_default="all"
        ),
        sa.UniqueConstraint("meeting_id", name="uq_meeting_qa_meeting"),
    )

    # ---------- meeting_agendas ----------
    op.create_table(
        "meeting_agendas",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="SET NULL"),
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("body_json", sa.Text()),
        sa.Column("visibility", sa.String(16), nullable=False, server_default="private"),
        sa.Column("in_trash", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("trashed_at", sa.DateTime()),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("deleted_at", sa.DateTime()),
    )
    op.create_index("ix_meeting_agendas_user_id", "meeting_agendas", ["user_id"])
    op.create_index("ix_meeting_agendas_meeting_id", "meeting_agendas", ["meeting_id"])

    # ---------- meeting_agenda_shares ----------
    op.create_table(
        "meeting_agenda_shares",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "agenda_id",
            sa.Integer(),
            sa.ForeignKey("meeting_agendas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("permission", sa.String(16), nullable=False, server_default="view"),
        sa.UniqueConstraint("agenda_id", "user_id", name="uq_agenda_share"),
    )

    # ---------- recordings ----------
    op.create_table(
        "recordings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("uuid", sa.String(64), nullable=False, unique=True),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "host_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("topic", sa.String(255), nullable=False),
        sa.Column("storage_type", sa.String(16), nullable=False),
        sa.Column("start_time", sa.DateTime()),
        sa.Column("duration_seconds", sa.Integer()),
        sa.Column("total_size_bytes", sa.Integer()),
        sa.Column("share_url", sa.String(1024)),
        sa.Column("password", sa.String(64)),
        sa.Column("has_transcript", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("in_trash", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("trashed_at", sa.DateTime()),
        sa.Column("expires_at", sa.DateTime()),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("deleted_at", sa.DateTime()),
    )
    op.create_index("ix_recordings_meeting_id", "recordings", ["meeting_id"])
    op.create_index("ix_recordings_host_id", "recordings", ["host_id"])
    op.create_index("ix_recordings_storage_type", "recordings", ["storage_type"])
    op.create_index("ix_recordings_in_trash", "recordings", ["in_trash"])

    # ---------- recording_files ----------
    op.create_table(
        "recording_files",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "recording_id",
            sa.Integer(),
            sa.ForeignKey("recordings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("file_type", sa.String(32), nullable=False),
        sa.Column("file_extension", sa.String(16)),
        sa.Column("file_size_bytes", sa.Integer()),
        sa.Column("download_url", sa.String(1024)),
        sa.Column("play_url", sa.String(1024)),
        sa.Column("recording_type", sa.String(64)),
        sa.Column("status", sa.String(16), nullable=False, server_default="completed"),
        sa.Column("in_trash", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("trashed_at", sa.DateTime()),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )
    op.create_index("ix_recording_files_recording_id", "recording_files", ["recording_id"])

    # ---------- recording_shares ----------
    op.create_table(
        "recording_shares",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "recording_id",
            sa.Integer(),
            sa.ForeignKey("recordings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("shared_with_email", sa.String(255)),
        sa.Column(
            "shared_with_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
        ),
        sa.Column("permission", sa.String(16), nullable=False, server_default="view"),
        sa.Column("expires_at", sa.DateTime()),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )

    # ---------- summaries ----------
    op.create_table(
        "summaries",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "host_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("topic", sa.String(255), nullable=False),
        sa.Column("meeting_uuid", sa.String(64)),
        sa.Column(
            "template", sa.String(64), nullable=False, server_default="general_template"
        ),
        sa.Column("summary_text", sa.Text()),
        sa.Column("next_steps", sa.Text()),
        sa.Column("summary_language", sa.String(16), nullable=False, server_default="en"),
        sa.Column("duration_seconds", sa.Integer()),
        sa.Column("started_at", sa.DateTime()),
        sa.Column("in_trash", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("trashed_at", sa.DateTime()),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("deleted_at", sa.DateTime()),
    )
    op.create_index("ix_summaries_meeting_id", "summaries", ["meeting_id"])
    op.create_index("ix_summaries_host_id", "summaries", ["host_id"])
    op.create_index("ix_summaries_started_at", "summaries", ["started_at"])

    # ---------- summary_sections ----------
    op.create_table(
        "summary_sections",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "summary_id",
            sa.Integer(),
            sa.ForeignKey("summaries.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("section_type", sa.String(32), nullable=False),
        sa.Column("title", sa.String(255)),
        sa.Column("body", sa.Text()),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_summary_sections_summary_id", "summary_sections", ["summary_id"])

    # ---------- summary_shares ----------
    op.create_table(
        "summary_shares",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "summary_id",
            sa.Integer(),
            sa.ForeignKey("summaries.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("shared_with_email", sa.String(255)),
        sa.Column(
            "shared_with_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
        ),
        sa.Column("permission", sa.String(16), nullable=False, server_default="view"),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )

    # ---------- whiteboards ----------
    op.create_table(
        "whiteboards",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("is_in_meeting", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="SET NULL"),
        ),
        sa.Column("storage_url", sa.String(1024)),
        sa.Column("last_edited_at", sa.DateTime()),
        sa.Column("in_trash", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("deleted_at", sa.DateTime()),
    )
    op.create_index("ix_whiteboards_owner_id", "whiteboards", ["owner_id"])

    # ---------- notes ----------
    op.create_table(
        "notes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="SET NULL"),
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("content_json", sa.Text()),
        sa.Column("is_my_note", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("in_trash", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("deleted_at", sa.DateTime()),
    )
    op.create_index("ix_notes_owner_id", "notes", ["owner_id"])
    op.create_index("ix_notes_meeting_id", "notes", ["meeting_id"])

    # ---------- clips ----------
    op.create_table(
        "clips",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("duration_seconds", sa.Integer()),
        sa.Column("file_url", sa.String(1024)),
        sa.Column("thumbnail_url", sa.String(1024)),
        sa.Column(
            "sharing_default",
            sa.String(32),
            nullable=False,
            server_default="anyone_with_link",
        ),
        sa.Column("require_passcode", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "require_email_for_guests", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column("in_trash", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("deleted_at", sa.DateTime()),
    )
    op.create_index("ix_clips_owner_id", "clips", ["owner_id"])

    # ---------- clip_comments ----------
    op.create_table(
        "clip_comments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "clip_id",
            sa.Integer(),
            sa.ForeignKey("clips.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "author_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )
    op.create_index("ix_clip_comments_clip_id", "clip_comments", ["clip_id"])

    # ---------- ai_docs ----------
    op.create_table(
        "ai_docs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("content_json", sa.Text()),
        sa.Column("last_viewed_at", sa.DateTime()),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("deleted_at", sa.DateTime()),
    )
    op.create_index("ix_ai_docs_owner_id", "ai_docs", ["owner_id"])

    # ---------- tasks ----------
    op.create_table(
        "tasks",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "owner_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "summary_id",
            sa.Integer(),
            sa.ForeignKey("summaries.id", ondelete="SET NULL"),
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("due_date", sa.Date()),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column(
            "assignee_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )
    op.create_index("ix_tasks_owner_id", "tasks", ["owner_id"])
    op.create_index("ix_tasks_status", "tasks", ["status"])

    # ---------- recent_activity ----------
    op.create_table(
        "recent_activity",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("entity_type", sa.String(32), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("icon", sa.String(32)),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("href", sa.String(1024)),
        sa.Column(
            "last_viewed_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )
    op.create_index("idx_activity_user", "recent_activity", ["user_id", "last_viewed_at"])

    # ---------- promotional_offers ----------
    op.create_table(
        "promotional_offers",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("body", sa.Text()),
        sa.Column("cta_label", sa.String(64)),
        sa.Column("cta_href", sa.String(1024)),
        sa.Column("image_url", sa.String(1024)),
        sa.Column("badge_label", sa.String(64)),
        sa.Column("starts_at", sa.DateTime()),
        sa.Column("ends_at", sa.DateTime()),
        sa.Column("target_plans_json", sa.Text()),
        sa.Column("is_active", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )

    # ---------- audit_log ----------
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "actor_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
        ),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("entity_type", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.Integer()),
        sa.Column("payload_json", sa.Text()),
        sa.Column("ip_address", sa.String(64)),
        sa.Column("user_agent", sa.String(512)),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )
    op.create_index("ix_audit_log_actor_id", "audit_log", ["actor_id"])
    op.create_index("idx_audit_entity", "audit_log", ["entity_type", "entity_id"])
    op.create_index("idx_audit_created", "audit_log", ["created_at"])


def downgrade() -> None:
    # Drop in reverse order to respect FK constraints
    op.drop_table("audit_log")
    op.drop_table("promotional_offers")
    op.drop_table("recent_activity")
    op.drop_table("tasks")
    op.drop_table("ai_docs")
    op.drop_table("clip_comments")
    op.drop_table("clips")
    op.drop_table("notes")
    op.drop_table("whiteboards")
    op.drop_table("summary_shares")
    op.drop_table("summary_sections")
    op.drop_table("summaries")
    op.drop_table("recording_shares")
    op.drop_table("recording_files")
    op.drop_table("recordings")
    op.drop_table("meeting_agenda_shares")
    op.drop_table("meeting_agendas")
    op.drop_table("meeting_qa")
    op.drop_table("meeting_polls")
    op.drop_table("meeting_interpretation")
    op.drop_table("meeting_attachments")
    op.drop_table("meeting_registrants")
    op.drop_table("meeting_participants")
    op.drop_table("meeting_alternative_hosts")
    op.drop_table("meeting_invitees")
    op.drop_table("meetings")
    op.drop_table("meeting_templates")
    op.drop_table("calendar_integrations")
    op.drop_table("personal_contacts")
    op.drop_table("personal_devices")
    op.drop_table("user_settings")
    op.drop_table("user_sessions")
    op.drop_table("user_licenses")
    op.drop_table("user_linked_accounts")
    op.drop_table("users")
