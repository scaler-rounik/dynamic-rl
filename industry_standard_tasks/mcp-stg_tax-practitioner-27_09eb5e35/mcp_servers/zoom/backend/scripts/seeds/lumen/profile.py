"""Sarah Mitchell's profile fields, linked accounts, sessions, and devices.

Sarah is the single user (user_id=1). Her row already exists from
seed_default_user; the seeder updates the relevant columns and seeds
related rows.
"""

from __future__ import annotations

PROFILE: dict[str, object] = {
    "email": "sarah.mitchell@lumenacademy.com",
    "display_name": "Sarah Mitchell",
    "first_name": "Sarah",
    "last_name": "Mitchell",
    "avatar_initials_color": "#3a8d6b",
    "phone": "(415) 555-0142",
    "phone_country_code": "+1",
    "phone_label": "Mobile",
    "department": "Engineering Education",
    "job_title": "Senior Instructor & Founder",
    "location": "San Francisco, CA, USA",
    "company": "Lumen Academy",
    "name_pronunciation": "SAIR-uh MITCH-ull",
    "manager": None,
    "language": "en",
    "time_zone": "America/Los_Angeles",
    "date_format": "mm/dd/yyyy",
    "time_format": "12h",
    "plan_type": "workplace_pro",
    "plan_label": "Lumen Academy Founder",
    "pmi": "86080747370",
    "pmi_passcode": "K9mZg7",
    "pmi_use_for_instant": 1,
    "host_key": "482915",
    "sign_in_email": "sarah.mitchell@lumenacademy.com",
    "zmail": "sarah@lumen.zmail.com",
    "is_account_owner": 1,
}


# Licenses to seed for Sarah (Lumen Academy plan looks meatier than basic).
LICENSES: list[tuple[str, str, str | None]] = [
    ("Zoom Chat", "Enabled", None),
    ("Zoom Meetings", "Enabled", "300 participants"),
    ("Zoom Whiteboard", "Enabled", "Unlimited boards with advanced features"),
    ("Zoom Scheduler", "Enabled", None),
    ("Zoom Mail and Calendar", "Enabled", None),
    ("Zoom Clips Plus", "Enabled", None),
    ("AI Companion", "Enabled", "Lumen Academy add-on"),
    ("Cloud Storage", "Enabled", "1 TB"),
]


# Linked third-party accounts.
LINKED_ACCOUNTS: list[tuple[str, str]] = [
    ("Google", "google-acct-sarah-mitchell"),
    ("Slack", "slack-T01LUMEN-Usarah"),
    ("Microsoft", "msft-acct-sarah-mitchell"),
]


# Active sessions (single current device after the trim_user_sessions migration).
SESSIONS: list[tuple[str, str, str, str, str, int]] = [
    ("Chrome", "Chrome 147.0", "macOS 15.4",
     "San Francisco, California, United States",
     "2026-05-05 08:42:00", 1),
]


# Personal devices listed in the Profile > Devices section.
DEVICES: list[tuple[str, str, str, str, str]] = [
    ("Sarah's MacBook Pro", "laptop", "macOS 15.4", "1.0.42", "2026-05-05 08:42:00"),
    ("Sarah's iPhone", "mobile", "iOS 18.5", "1.0.42", "2026-05-05 07:18:00"),
    ("Office Zoom Room", "zoom_room", "ZoomRoom 5.18", "5.18.0", "2026-05-04 18:05:00"),
]


# Calendar integration record.
CALENDAR_INTEGRATION = {
    "provider": "Google",
    "account_email": "sarah.mitchell@lumenacademy.com",
    "is_connected": 1,
    "bidirectional_sync": 1,
    "show_invited_meetings": 1,
    "hide_external_invites": 0,
}
