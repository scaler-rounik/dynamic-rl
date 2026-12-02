"""seed_employees

Revision ID: seed_employees_001
Revises: seed_extra_meetings_001
Create Date: 2026-04-29 10:00:00.000000

Inserts 30 American-named employees (id 2..31) for invitee search.
Idempotent on email unique constraint.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "seed_employees_001"
down_revision: Union[str, None] = "seed_extra_meetings_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_PALETTE = [
    "#007c7c", "#b36200", "#1a73e8", "#c41d4d", "#5e4fa2",
    "#2d8a3e", "#d97706", "#6d28d9", "#0891b2", "#be185d",
]

_EMPLOYEES: list[tuple[str, str]] = [
    ("John", "Smith"),
    ("Sarah", "Johnson"),
    ("Michael", "Brown"),
    ("Emily", "Davis"),
    ("Robert", "Wilson"),
    ("Jessica", "Miller"),
    ("William", "Moore"),
    ("Ashley", "Taylor"),
    ("David", "Anderson"),
    ("Amanda", "Thomas"),
    ("James", "Jackson"),
    ("Jennifer", "White"),
    ("Christopher", "Harris"),
    ("Lauren", "Martin"),
    ("Matthew", "Thompson"),
    ("Nicole", "Garcia"),
    ("Daniel", "Martinez"),
    ("Megan", "Robinson"),
    ("Joseph", "Clark"),
    ("Stephanie", "Rodriguez"),
    ("Andrew", "Lewis"),
    ("Rachel", "Lee"),
    ("Brandon", "Walker"),
    ("Elizabeth", "Hall"),
    ("Joshua", "Allen"),
    ("Hannah", "Young"),
    ("Ryan", "King"),
    ("Brittany", "Wright"),
    ("Tyler", "Scott"),
    ("Samantha", "Green"),
]


def upgrade() -> None:
    conn = op.get_bind()
    for idx, (first, last) in enumerate(_EMPLOYEES):
        email = f"{first.lower()}.{last.lower()}@example.com"
        display = f"{first} {last}"
        color = _PALETTE[idx % len(_PALETTE)]
        # Deterministic PMI: 11-digit string starting with 4 + zero-padded idx
        pmi = f"4{str(idx + 1).zfill(10)}"
        conn.execute(
            text(
                """
                INSERT OR IGNORE INTO users (
                    email, display_name, first_name, last_name,
                    avatar_initials_color, time_zone, language, date_format, time_format,
                    plan_type, pmi, pmi_use_for_instant, is_account_owner
                ) VALUES (
                    :email, :display, :first, :last,
                    :color, 'America/Los_Angeles', 'en', 'mm/dd/yyyy', '12h',
                    'workplace_basic', :pmi, 0, 0
                )
                """
            ),
            {
                "email": email,
                "display": display,
                "first": first,
                "last": last,
                "color": color,
                "pmi": pmi,
            },
        )


def downgrade() -> None:
    conn = op.get_bind()
    for first, last in _EMPLOYEES:
        email = f"{first.lower()}.{last.lower()}@example.com"
        conn.execute(text("DELETE FROM users WHERE email = :email"), {"email": email})
