"""Seed Shared by others: files other users have shared with the current user.

Filename convention for this seeder: any file in
``backend/data/seed_uploads/`` whose name starts with ``shared_<senderslug>_``
is materialized as a SharedWithMeFile from that sender to the current user.

Slug must match a user id minus the ``user_`` prefix. Example:

  shared_rohan_verma_practice_test_1.pdf  → from user_rohan_verma
  shared_priya_iyer_vocab_notes.pdf       → from user_priya_iyer
  shared_sandeep_joshi_college_list.pdf   → from user_sandeep_joshi

Files that don't match this convention are picked up by ``seed_welcome.py``
as the current user's own documents instead.

Bytes stay in ``seed_uploads/``; we only upsert metadata. The
``storage_path`` column is APP_ROOT-relative so the same DB resolves on
any machine.
"""

from __future__ import annotations

import hashlib
import mimetypes
from datetime import datetime, timedelta
from pathlib import Path

from app.config import APP_ROOT
from app.models import SharedWithMeFile, UploadedFile, User
from app.services.current_user import get_current_user_id
from app.services.file_storage import SEED_UPLOAD_DIR, to_relative_storage_path
from scripts.seeds.seed_users import OTHER_USERS
from scripts.seeds.seed_utils import yesterday_at_local


SHARED_PREFIX = "shared_"

# Prefix that marks a row as backed by a file in seed_uploads/. Used to
# scope orphan-cleanup to seed-owned shared rows so we never touch
# runtime uploads (which live under backend/data/uploads/).
_SEED_PATH_PREFIX = to_relative_storage_path(SEED_UPLOAD_DIR) + "/"


def _today_at(hour: int, minute: int) -> datetime:
    """Yesterday at ``hour:minute`` in local time, stored as naive UTC.

    See seed_welcome._today_at for the rationale — keeps seed activity in
    a believable "yesterday" window across timezones, so freshly opened
    files always rank newer.
    """
    return yesterday_at_local(hour, minute)


def _stable_file_id(filename: str) -> str:
    return hashlib.sha256(f"shared_file::{filename}".encode()).hexdigest()[:32]


def _stable_share_id(filename: str) -> str:
    return hashlib.sha256(f"share::{filename}".encode()).hexdigest()[:32]


def _content_type(name: str) -> str:
    guessed, _ = mimetypes.guess_type(name)
    if guessed:
        return guessed
    if name.lower().endswith(".pdf"):
        return "application/pdf"
    return "application/octet-stream"


# Build a slug → user_id map once. Slug is the user_id with the leading
# "user_" stripped; e.g. "user_rohan_verma" → "rohan_verma".
_SLUG_TO_USER_ID: dict[str, str] = {
    user["id"].removeprefix("user_"): user["id"] for user in OTHER_USERS
}


def _parse_shared_filename(name: str) -> tuple[str, str] | None:
    """Return (sender_user_id, display_name) or None when ``name`` doesn't match.

    The longest-matching slug wins so that two-word slugs like
    ``rohan_verma`` aren't accidentally truncated to ``rohan``.
    """
    if not name.startswith(SHARED_PREFIX):
        return None
    rest = name[len(SHARED_PREFIX):]  # drop "shared_"
    # Try slugs longest-first to avoid partial matches.
    for slug in sorted(_SLUG_TO_USER_ID.keys(), key=len, reverse=True):
        prefix = f"{slug}_"
        if rest.startswith(prefix):
            sender_id = _SLUG_TO_USER_ID[slug]
            remainder = rest[len(prefix):]
            display_stem = Path(remainder).stem.replace("_", " ").strip()
            display = display_stem + Path(remainder).suffix
            return sender_id, display
    return None


def _list_shared_seed_files() -> list[tuple[Path, str, str]]:
    """Every shared_*.* file paired with its sender_id and display name."""
    if not SEED_UPLOAD_DIR.exists():
        return []
    out: list[tuple[Path, str, str]] = []
    for p in sorted(SEED_UPLOAD_DIR.iterdir()):
        if not p.is_file() or not p.name.startswith(SHARED_PREFIX):
            continue
        parsed = _parse_shared_filename(p.name)
        if parsed is None:
            print(
                f"    ⚠ Skipping {p.name}: prefix doesn't match any seeded "
                f"user slug (expected one of: {sorted(_SLUG_TO_USER_ID)})."
            )
            continue
        sender_id, display = parsed
        out.append((p, sender_id, display))
    return out


def _materialize_share(
    db, source: Path, sender_id: str, display: str, shared_at: datetime
) -> None:
    file_id = _stable_file_id(source.name)
    share_id = _stable_share_id(source.name)
    content_type = _content_type(source.name)
    size = source.stat().st_size
    storage_rel = to_relative_storage_path(source)

    file_row = db.get(UploadedFile, file_id)
    if file_row is None:
        db.add(
            UploadedFile(
                id=file_id,
                name=display,
                original_path=f"Shared/{display}",
                content_type=content_type,
                size=size,
                storage_path=storage_rel,
            )
        )
    else:
        file_row.name = display
        file_row.original_path = f"Shared/{display}"
        file_row.content_type = content_type
        file_row.size = size
        file_row.storage_path = storage_rel
        file_row.deleted_at = None

    share_row = db.get(SharedWithMeFile, share_id)
    if share_row is None:
        db.add(
            SharedWithMeFile(
                id=share_id,
                recipient_id=get_current_user_id(),
                sender_id=sender_id,
                file_id=file_id,
                sharing="Shared",
                opened=False,
                shared_at=shared_at,
            )
        )
    else:
        share_row.recipient_id = get_current_user_id()
        share_row.sender_id = sender_id
        share_row.file_id = file_id
        share_row.sharing = "Shared"
        share_row.opened = False
        share_row.shared_at = shared_at


def _prune_orphan_shared_seed_rows(db, current_file_ids: set[str]) -> int:
    """Delete seed-owned shared UploadedFile + SharedWithMeFile rows whose
    source file is gone from seed_uploads/.

    Scope is the same as seed_welcome's pruner — only rows whose
    ``storage_path`` points under ``seed_uploads/`` are candidates, so
    runtime uploads stay untouched. We additionally restrict to filenames
    that start with ``shared_`` so we don't accidentally remove a row
    that's owned by the welcome seeder. The SharedWithMeFile row goes
    first to satisfy the FK, then the UploadedFile.
    """
    stale_files = (
        db.query(UploadedFile)
        .filter(UploadedFile.storage_path.like(f"{_SEED_PATH_PREFIX}%"))
        .all()
    )
    removed = 0
    for file_row in stale_files:
        if file_row.id in current_file_ids:
            continue
        filename = (APP_ROOT / file_row.storage_path).name
        if not filename.startswith(SHARED_PREFIX):
            continue
        share_rows = (
            db.query(SharedWithMeFile)
            .filter(SharedWithMeFile.file_id == file_row.id)
            .all()
        )
        for share in share_rows:
            db.delete(share)
        db.delete(file_row)
        removed += 1
    return removed


def seed_shared_with_me(db) -> None:
    print("  → Seeding Shared by others...")

    # Sanity check: every sender slug must resolve to a User row that the
    # users seeder has already inserted. If someone reorders seeders this
    # raises early instead of producing a confusing FK violation.
    for slug, user_id in _SLUG_TO_USER_ID.items():
        if db.get(User, user_id) is None:
            raise RuntimeError(
                f"Sender '{user_id}' (slug '{slug}') is missing — run "
                "seed_users before seed_shared_with_me."
            )

    files = _list_shared_seed_files()
    if not files:
        print(
            "    ⚠ No shared_<sender>_*.* files found in seed_uploads/ — "
            "Shared by others will be empty."
        )

    # Newest-first staggered timestamps, mirroring the Welcome seeder.
    # Use timedelta so offsets walk across the hour boundary instead of
    # clamping to :00 when minutes would go negative.
    current_file_ids: set[str] = set()
    base = _today_at(12, 0)
    for index, (source, sender_id, display) in enumerate(files):
        shared_at = base - timedelta(hours=index, minutes=index * 23)
        _materialize_share(db, source, sender_id, display, shared_at)
        current_file_ids.add(_stable_file_id(source.name))

    pruned = _prune_orphan_shared_seed_rows(db, current_file_ids)

    db.flush()
    pruned_suffix = f", pruned {pruned} orphan(s)" if pruned else ""
    print(f"    ✓ Upserted {len(files)} shared file(s){pruned_suffix}")
