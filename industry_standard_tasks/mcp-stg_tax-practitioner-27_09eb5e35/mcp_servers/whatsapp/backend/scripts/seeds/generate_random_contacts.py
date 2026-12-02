"""One-time generator: build ~100 offline seed contacts from randomuser.me.

This script needs network access and is run by hand (not part of the seed
pipeline). It:

  1. Fetches people from a public random-user API with a fixed ``seed`` so
     results are reproducible.
  2. De-dupes by portrait URL (randomuser serves from a finite portrait pool)
     so every contact gets a distinct avatar.
  3. Downloads each portrait into ``frontend/public/seed-assets/avatars/`` so it
     is served locally — no external links, works fully offline.
  4. Writes the contact rows to ``app/seed_data/random_contacts.json`` in the
     exact shape ``seed_whatsapp._seed_contacts`` expects.

Run with:  uv run python scripts/seeds/generate_random_contacts.py

The generated JSON + downloaded images are the committed artifacts; the seed
itself (``scripts/seed.py``) then runs offline against them.
"""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import Any

# ── Paths ────────────────────────────────────────────────────────────────────
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
OUT_JSON = BACKEND_DIR / "app" / "seed_data" / "random_contacts.json"
AVATAR_DIR = PROJECT_ROOT / "frontend" / "public" / "seed-assets" / "avatars"
AVATAR_URL_PREFIX = "/seed-assets/avatars"

# ── Config ─────────────────────────────────────────────────────────────────--
COUNT = 100
SEED = "rlwhatsapp2026"  # fixed → reproducible people on re-run
OVERFETCH = 80  # extra results so we can dedupe portraits down to COUNT distinct
NAT = "in"  # match the existing Indian-themed seed
# Endpoint template is read from the environment so the repo ships no external
# URL literal. Set RANDOMUSER_API_URL to a randomuser.me-style template that
# accepts {n}/{nat}/{seed} and an &inc=gender,name,login,picture query.
API = os.environ.get("RANDOMUSER_API_URL", "")
USER_AGENT = "rl_whatsapp-seed-generator/1.0"

# ── Deterministic flavour pools (index-driven, no RNG → stable re-runs) ────────
ABOUT_POOL = [
    "Hey there! I am using WhatsApp.",
    "Available",
    "Busy",
    "At work",
    "In a meeting",
    "Can't talk, WhatsApp only",
    "Battery about to die",
    "Urgent calls only",
    "At the gym 💪",
    "Sleeping 😴",
    "Coffee first ☕",
    "Living the dream 🌸",
    "Work hard, travel harder ✈️",
    "Be your own reason to smile 🙂",
    None,
    None,
]


def _digits_jid(index: int) -> tuple[str, str]:
    """Return (phone_e164, jid) — synthetic, unique, +91 70xxxxxxxx range.

    Uses the 70 mobile prefix so generated numbers never collide with the
    hand-curated contacts (which use 98/99 prefixes).
    """
    national = f"70{index:08d}"  # 10 digits: 70 + 8-digit sequence
    e164 = f"+91{national}"
    jid = f"91{national}@s.whatsapp.net"
    return e164, jid


def _fetch(url: str) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (trusted URL)
        return json.loads(resp.read().decode("utf-8"))


def _download_image(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310
        dest.write_bytes(resp.read())


def main() -> None:
    AVATAR_DIR.mkdir(parents=True, exist_ok=True)

    if not API:
        raise SystemExit(
            "Set RANDOMUSER_API_URL (a randomuser.me-style template with "
            "{n}/{nat}/{seed}) to run this offline-seed generator."
        )
    url = API.format(n=COUNT + OVERFETCH, nat=NAT, seed=SEED)
    print(f"→ Fetching {COUNT + OVERFETCH} people (seed={SEED})...")
    payload = _fetch(url)
    people = payload.get("results", [])

    # De-dupe by portrait URL so every contact gets a distinct avatar.
    seen_portraits: set[str] = set()
    unique: list[dict[str, Any]] = []
    for p in people:
        portrait = p["picture"]["large"]
        if portrait in seen_portraits:
            continue
        seen_portraits.add(portrait)
        unique.append(p)
        if len(unique) == COUNT:
            break

    if len(unique) < COUNT:
        raise SystemExit(
            f"Only {len(unique)} distinct portraits available; "
            f"increase OVERFETCH (got {len(people)} raw results)."
        )

    print(f"→ Got {len(unique)} people with distinct portraits. Downloading avatars...")

    contacts: list[dict[str, Any]] = []
    for i, p in enumerate(unique, start=1):
        cid = f"c_rnd_{i:03d}"
        first = p["name"]["first"]
        last = p["name"]["last"]
        full_name = f"{first} {last}"
        e164, jid = _digits_jid(i)

        # Download portrait → frontend/public/seed-assets/avatars/<cid>.jpg
        img_dest = AVATAR_DIR / f"{cid}.jpg"
        _download_image(p["picture"]["large"], img_dest)

        is_my_contact = (i % 4) != 0  # ~75% saved in address book
        is_business = (i % 10) == 0  # ~10% business accounts
        is_verified = is_business and (i % 20) == 0
        is_blocked = (i % 37) == 0  # a small handful blocked
        about = ABOUT_POOL[i % len(ABOUT_POOL)]

        contacts.append(
            {
                "id": cid,
                "jid": jid,
                "phone_e164": e164,
                "saved_name": full_name if is_my_contact else None,
                "push_name": first,
                "about": about,
                "profile_picture_url": f"{AVATAR_URL_PREFIX}/{cid}.jpg",
                "is_business": is_business,
                "is_verified": is_verified,
                "is_blocked": is_blocked,
                "is_my_contact": is_my_contact,
                "is_wa_contact": True,
                "sync_state": "saved" if is_my_contact else "unknown",
            }
        )
        if i % 20 == 0:
            print(f"   …{i}/{COUNT}")

    OUT_JSON.write_text(json.dumps(contacts, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"✓ Wrote {len(contacts)} contacts → {OUT_JSON.relative_to(PROJECT_ROOT)}")
    print(f"✓ Downloaded {len(contacts)} avatars → {AVATAR_DIR.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
