"""Seed demo status (stories) data so the Status panel shows Recent / Viewed /
Hidden segments populated.

Status authors must be ``users`` rows (``Status.sender_user_id`` -> ``users.id``)
while display name + avatar are resolved from the owner's matching ``contacts``
row (by jid). The base seed only creates contacts, so this script promotes a
handful of contacts into status authors and attaches updates to them.

Idempotent: it removes its own previously-inserted rows (id prefixes
``u_demo_`` / ``st_demo_``) before re-inserting, so it is safe to re-run after
``pnpm seed``.

Run from the backend directory:
    uv run python scripts/seed_demo_statuses.py
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_current_user_id, get_settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models import Contact, Status, StatusView, User  # noqa: E402

# Existing seeded media assets reused as image-status content.
IMG = "/seed-assets/launch-shot.jpg"
TIER = "/seed-assets/tier-growth.jpg"
TIER2 = "/seed-assets/tier-enterprise.jpg"

# bucket -> list of (contact_id, [status specs]); each spec is one story slide.
# A spec is either {"text": ..., "bg": ...} or {"image": url, "caption": ...},
# plus "hours_ago" for ordering. Ring segment count == number of specs.
TEXT_BG = ["#0a7cff", "#ff7b6b", "#21c063", "#7d3aed", "#f5a623"]


def _text(body: str, bg: str, hours_ago: float) -> dict:
    return {"type": "text", "text": body, "bg": bg, "hours_ago": hours_ago}


def _image(url: str, caption: str | None, hours_ago: float) -> dict:
    return {"type": "image", "image": url, "caption": caption, "hours_ago": hours_ago}


RECENT = [
    ("c_rnd_002", [
        _text("Ship day! 🚀", TEXT_BG[2], 0.4),
        _image(IMG, "Launch wall", 1.2),
        _text("Thanks to the whole team 💚", TEXT_BG[0], 2.0),
    ]),
    ("c_rnd_006", [
        _image(TIER, "weekend trails", 0.8),
        _text("missing the hills already", TEXT_BG[3], 3.5),
    ]),
    ("c_rnd_008", [
        _text("New warehouse is live in Pune.", TEXT_BG[4], 5.0),
    ]),
    ("c_rnd_001", [
        _image(TIER2, None, 6.5),
    ]),
]

VIEWED = [
    ("c_rnd_004", [
        _text("Q2 numbers looking 🔥", TEXT_BG[1], 9.0),
        _text("DM me for the deck", TEXT_BG[0], 10.0),
    ]),
    ("c_rnd_010", [
        _image(IMG, "Campaign go-live", 12.0),
    ]),
    ("c_rnd_003", [
        _text("Good morning ☀️", TEXT_BG[2], 14.0),
        _image(TIER, None, 15.0),
        _text("coffee #3", TEXT_BG[4], 16.0),
    ]),
]

HIDDEN = [
    ("c_rnd_007", [
        _text("Fund III is closing soon.", TEXT_BG[3], 7.0),
    ]),
    ("c_rnd_005", [
        _image(TIER2, "demo day", 8.0),
        _text("pitches all week", TEXT_BG[1], 11.0),
    ]),
]


def _resolve_now() -> datetime:
    """Anchor demo timestamps to the env's configured clock.

    The app freezes ``datetime.utcnow()`` to ``current_date`` at startup (see
    app.datetime_override), and the status feed filters ``expires_at > utcnow()``.
    Anchoring the seed to that same clock keeps the demo statuses inside their 24h
    window for the feed — deterministic when a frozen clock is configured, real
    time otherwise.
    """
    iso = get_settings().current_date
    if iso:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).replace(tzinfo=None)
    return datetime.utcnow()


def _cleanup(db) -> None:
    demo_status_ids = [s.id for s in db.query(Status).filter(Status.id.like("st_demo_%")).all()]
    if demo_status_ids:
        db.query(StatusView).filter(StatusView.status_id.in_(demo_status_ids)).delete(
            synchronize_session=False
        )
    db.query(Status).filter(Status.id.like("st_demo_%")).delete(synchronize_session=False)
    db.query(User).filter(User.id.like("u_demo_%")).delete(synchronize_session=False)
    # Flush (not commit) so DELETEs land before the re-inserts below, while
    # staying inside the caller's transaction.
    db.flush()


def _add_author(
    db, owner_id: str, now: datetime, idx: int, contact_id: str, specs: list[dict]
) -> list[str]:
    contact = (
        db.query(Contact)
        .filter(Contact.owner_user_id == owner_id, Contact.id == contact_id)
        .first()
    )
    if contact is None:
        print(f"    ⚠ skipping {contact_id} (not found)")
        return []

    user_id = f"u_demo_{idx:02d}"
    db.add(
        User(
            id=user_id,
            jid=contact.jid,
            phone_e164=contact.phone_e164,
            push_name=contact.saved_name or contact.push_name,
            profile_picture_url=contact.profile_picture_url,
            is_business=contact.is_business,
            is_verified=contact.is_verified,
        )
    )
    db.flush()

    status_ids: list[str] = []
    for j, spec in enumerate(specs):
        created = now - timedelta(hours=float(spec["hours_ago"]))
        sid = f"st_demo_{idx:02d}_{j}"
        db.add(
            Status(
                id=sid,
                sender_user_id=user_id,
                type=spec["type"],
                text_content=spec.get("text"),
                media_url=spec.get("image"),
                media_mimetype="image/jpeg" if spec["type"] == "image" else None,
                background_color=spec.get("bg"),
                font="sans_serif" if spec["type"] == "text" else None,
                caption=spec.get("caption"),
                created_at=created,
                expires_at=created + timedelta(days=365),
                audience="my_contacts",
            )
        )
        status_ids.append(sid)
    return status_ids


def seed_demo_statuses(db, owner_id: str | None = None) -> None:
    """Seed demo Recent/Viewed/Hidden status authors into ``db``.

    Idempotent (removes its own ``u_demo_*`` / ``st_demo_*`` rows first). The
    caller owns the transaction — this function flushes but does not commit, so
    it can run standalone (via ``main``) or inside the main seed pass
    (``seed_whatsapp``).
    """
    if owner_id is None:
        owner_id = get_current_user_id()
    now = _resolve_now()

    _cleanup(db)
    idx = 0

    print("    → Seeding demo statuses (Recent/Viewed/Hidden)")
    for contact_id, specs in RECENT:
        _add_author(db, owner_id, now, idx, contact_id, specs)
        idx += 1

    for contact_id, specs in VIEWED:
        sids = _add_author(db, owner_id, now, idx, contact_id, specs)
        for sid in sids:
            db.add(StatusView(status_id=sid, viewer_user_id=owner_id, viewed_at=now))
        idx += 1

    for contact_id, specs in HIDDEN:
        _add_author(db, owner_id, now, idx, contact_id, specs)
        contact = (
            db.query(Contact)
            .filter(Contact.owner_user_id == owner_id, Contact.id == contact_id)
            .first()
        )
        if contact is not None:
            contact.status_muted = True
        idx += 1

    db.flush()


def main() -> None:
    db = SessionLocal()
    try:
        seed_demo_statuses(db)
        db.commit()
        print("✅ Demo statuses seeded.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
