"""Seed user profiles.

Eight users total:

* The current user (Aanya Sharma) — the active "you" in the app, keyed
  by ``settings.current_user_id``.
* Seven other users — used as senders for "Shared by others" and (when
  comments/mentions land) as the candidate pool for @-mentions and
  collaborator pickers.

The roles are SAT-context: a tutor, a college counselor, study partners,
and a peer group. We keep the list small and realistic — eight people is
enough to populate every list view convincingly without seeding noise.
"""

from __future__ import annotations

from app.config import settings
from app.models import User


# Stable ids let the seed be idempotent and let other seed scripts (shared
# by others, mentions in the future) reference these users by id without
# guessing autoincrement values.
CURRENT_USER = {
    "id": settings.current_user_id,
    "name": "Aanya Sharma",
    "email": "aanya.sharma@scalerstudents.com",
    "role": "student",
}

OTHER_USERS = [
    {
        "id": "user_rohan_verma",
        "name": "Rohan Verma",
        "email": "rohan.verma@scalerprep.com",
        "role": "tutor",
    },
    {
        "id": "user_priya_iyer",
        "name": "Priya Iyer",
        "email": "priya.iyer@scalerstudents.com",
        "role": "study_partner",
    },
    {
        "id": "user_vikram_mehta",
        "name": "Vikram Mehta",
        "email": "vikram.mehta@scalerstudents.com",
        "role": "peer",
    },
    {
        "id": "user_anjali_kapoor",
        "name": "Anjali Kapoor",
        "email": "anjali.kapoor@scalerstudents.com",
        "role": "peer",
    },
    {
        "id": "user_sandeep_joshi",
        "name": "Sandeep Joshi",
        "email": "sandeep.joshi@scalercounsel.com",
        "role": "counselor",
    },
    {
        "id": "user_kabir_patel",
        "name": "Kabir Patel",
        "email": "kabir.patel@scalerstudents.com",
        "role": "peer",
    },
    {
        "id": "user_meera_nair",
        "name": "Meera Nair",
        "email": "meera.nair@scalerstudents.com",
        "role": "peer",
    },
]


SEED_USERS = [CURRENT_USER, *OTHER_USERS]


def seed_users(db) -> None:
    print("  → Seeding Users...")

    upserted = 0
    for record in SEED_USERS:
        existing = db.get(User, record["id"])
        if existing is None:
            db.add(
                User(
                    id=record["id"],
                    name=record["name"],
                    email=record["email"],
                )
            )
        else:
            existing.name = record["name"]
            existing.email = record["email"]
        upserted += 1

    db.flush()
    print(f"    ✓ Upserted {upserted} user(s) (1 current + {len(OTHER_USERS)} others)")
