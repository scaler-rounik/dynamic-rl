"""Seed Welcome-screen content: the current user's own files + curated PDF Spaces.

This script is *adaptive*: it scans ``backend/data/seed_uploads/`` for
files and seeds an UploadedFile row + RecentItem row for everything that
isn't reserved for the "Shared by others" flow (those filenames start
with ``shared_`` and are handled by ``seed_shared_with_me.py``).

Bytes stay in ``seed_uploads/`` — we don't copy them anywhere. The
storage_path persisted in the DB is APP_ROOT-relative so the same row
resolves correctly on any developer's machine and inside Docker.
"""

from __future__ import annotations

import hashlib
import mimetypes
from datetime import datetime, timedelta
from pathlib import Path

from app.config import APP_ROOT
from app.models import CuratedSpace, RecentItem
from app.models.file import UploadedFile
from app.services.current_user import get_current_user_id
from app.services.file_storage import SEED_UPLOAD_DIR, to_relative_storage_path
from scripts.seeds.seed_utils import yesterday_at_local


# Prefix that marks a row as backed by a file in seed_uploads/. Used to
# scope orphan-cleanup to seed-owned rows so we never touch runtime
# uploads (which live under backend/data/uploads/).
_SEED_PATH_PREFIX = to_relative_storage_path(SEED_UPLOAD_DIR) + "/"


# Files starting with this prefix are seeded by seed_shared_with_me.py
# instead of as the current user's own documents.
SHARED_PREFIX = "shared_"

# Files starting with this prefix are owned by the current user but flagged
# as outbound shares so they project under "Shared by you" (the welcome.py
# endpoint filters recent_items where sharing != "Only you"). Bytes still
# live in seed_uploads/ — no separate copy.
SENTBY_PREFIX = "sentby_"


def _today_at(hour: int, minute: int) -> datetime:
    """Anchor seed times to ``hour:minute`` *yesterday* in local time, stored
    as a naive UTC datetime so the FE displays them correctly and they always
    sort below today's real uploads in the Recent list.
    """
    return yesterday_at_local(hour, minute)


def _stable_id(filename: str) -> str:
    """Derive a stable 32-char hex id from the filename.

    Reseeding always produces the same id for the same filename so the
    UploadedFile + RecentItem rows are upserted in place rather than
    accumulating duplicates.
    """
    return hashlib.sha256(f"seed::{filename}".encode()).hexdigest()[:32]


def _content_type(name: str) -> str:
    guessed, _ = mimetypes.guess_type(name)
    if guessed:
        return guessed
    if name.lower().endswith(".pdf"):
        return "application/pdf"
    return "application/octet-stream"


def _kind_for(name: str, content_type: str) -> str:
    """Mirror RecentKind on the frontend (WelcomeMain/types.ts)."""
    lower = name.lower()
    if content_type == "application/pdf" or lower.endswith(".pdf"):
        return "pdf"
    if content_type.startswith("image/"):
        return "image"
    return "other"


def _display_name(filename: str) -> str:
    """Strip the optional ``sentby_`` prefix and prettify the rest."""
    stem = Path(filename).stem
    if stem.startswith(SENTBY_PREFIX):
        stem = stem[len(SENTBY_PREFIX):]
    return stem.replace("_", " ").strip()


def _list_owned_seed_files() -> list[Path]:
    """Every file in seed_uploads/ that isn't an inbound share.

    Inbound ``shared_<sender>_*`` files belong to the shared-with-me
    seeder. Everything else — plain filenames AND ``sentby_*`` outbound
    shares — belongs here as the current user's own documents.
    """
    if not SEED_UPLOAD_DIR.exists():
        return []
    return sorted(
        p
        for p in SEED_UPLOAD_DIR.iterdir()
        if p.is_file() and not p.name.startswith(SHARED_PREFIX)
    )


SEED_CURATED_SPACES = [
    {
        "id": "curated_001",
        "title": "Learn About PDF Spaces",
        "description": "See what PDF Spaces can do, how it can help you, and easy ways to get started using it",
        "cover_image": "/images/curated-spaces/learn-about-pdf-spaces.jpg",
        "file_count": 5,
        "sort_order": 1,
    },
    {
        "id": "curated_002",
        "title": "How to Hit Your First $100k with Mrs. Dow Jones",
        "description": "Use her smart money strategies to hit your first big milestone",
        "cover_image": "/images/curated-spaces/first-100k-mrs-dow-jones.jpg",
        "file_count": 5,
        "sort_order": 2,
    },
    {
        "id": "curated_003",
        "title": "Brainstorm Like a Marketing Genius",
        "description": "Learn how to rock a brainstorm session and use the PDF Space to think with you",
        "cover_image": "/images/curated-spaces/brainstorm-marketing.jpg",
        "file_count": 5,
        "sort_order": 3,
    },
]


def _materialize_owned_file(db, source: Path, opened_at: datetime) -> None:
    """Upsert UploadedFile + RecentItem pointing at ``source`` in seed_uploads/.

    Files prefixed ``sentby_`` are still owned by the current user but get
    ``sharing="Shared"`` so the ``/shared-by-you`` projection picks them up.
    Everything else stays ``"Only you"``.
    """
    file_id = _stable_id(source.name)
    display = _display_name(source.name) + source.suffix
    content_type = _content_type(source.name)
    size = source.stat().st_size
    storage_rel = to_relative_storage_path(source)
    sharing = "Shared" if source.name.startswith(SENTBY_PREFIX) else "Only you"

    file_row = db.get(UploadedFile, file_id)
    if file_row is None:
        db.add(
            UploadedFile(
                id=file_id,
                name=display,
                # original_path mimics where the file would have lived on the
                # user's local disk so the FE renders a believable folder
                # column ("My Documents/<name>").
                original_path=f"My Documents/{display}",
                content_type=content_type,
                size=size,
                storage_path=storage_rel,
                created_at=opened_at,
            )
        )
    else:
        file_row.name = display
        file_row.original_path = f"My Documents/{display}"
        file_row.content_type = content_type
        file_row.size = size
        file_row.storage_path = storage_rel
        file_row.created_at = opened_at
        # Reseeding doubles as restore: clear the soft-delete marker so
        # files the user removed from Your Documents come back.
        file_row.deleted_at = None

    recent_row = db.get(RecentItem, file_id)
    if recent_row is None:
        db.add(
            RecentItem(
                id=file_id,
                user_id=get_current_user_id(),
                name=display,
                kind=_kind_for(display, content_type),
                sharing=sharing,
                size_bytes=size,
                opened_at=opened_at,
                starred=0,
                file_path="My Documents",
            )
        )
    else:
        recent_row.user_id = get_current_user_id()
        recent_row.name = display
        recent_row.kind = _kind_for(display, content_type)
        recent_row.sharing = sharing
        recent_row.size_bytes = size
        recent_row.opened_at = opened_at
        recent_row.starred = 0
        recent_row.file_path = "My Documents"


def _prune_orphan_owned_seed_rows(db, current_ids: set[str]) -> int:
    """Delete seed-owned UploadedFile rows whose source file is gone.

    "Seed-owned" = ``storage_path`` starts with ``backend/data/seed_uploads/``
    AND the filename isn't prefixed with ``shared_`` (those belong to the
    shared-with-me seeder, which has its own reconciliation pass).

    Without this pass, renaming or removing a file in ``seed_uploads/``
    leaves a dangling DB row pointing at a path that no longer exists —
    the FE would then list a "ghost" file in Your Documents and Recent
    that 404s on open. The paired RecentItem row is removed via the
    ``ondelete="CASCADE"`` on the file FK; we delete it explicitly here
    too because RecentItem only carries the id (not a file FK), so the
    cascade wouldn't otherwise cover it.
    """
    stale = (
        db.query(UploadedFile)
        .filter(UploadedFile.storage_path.like(f"{_SEED_PATH_PREFIX}%"))
        .all()
    )
    removed = 0
    for row in stale:
        if row.id in current_ids:
            continue
        # Skip files reserved for the shared-with-me flow — they're managed
        # by seed_shared_with_me.py and live under the same prefix.
        filename = (APP_ROOT / row.storage_path).name
        if filename.startswith(SHARED_PREFIX):
            continue
        recent_row = db.get(RecentItem, row.id)
        if recent_row is not None:
            db.delete(recent_row)
        db.delete(row)
        removed += 1
    return removed


def seed_welcome(db) -> None:
    print("  → Seeding owned files + curated PDF Spaces...")

    owned = _list_owned_seed_files()
    if not owned:
        print(
            "    ⚠ No files found in backend/data/seed_uploads/ — drop PDFs "
            "there to populate Your Documents and Recent."
        )
    # Stagger opened_at so the Recent rail shows a believable spread of
    # times rather than every file at the same minute. Newest-first via
    # timedelta so the offsets keep walking past the hour boundary instead
    # of clamping to :00 once the minute would go negative.
    current_ids: set[str] = set()
    base = _today_at(20, 30)
    for index, src in enumerate(owned):
        opened_at = base - timedelta(minutes=index * 17)
        _materialize_owned_file(db, src, opened_at)
        current_ids.add(_stable_id(src.name))

    pruned = _prune_orphan_owned_seed_rows(db, current_ids)

    for record in SEED_CURATED_SPACES:
        existing = db.get(CuratedSpace, record["id"])
        if existing is None:
            db.add(CuratedSpace(**record))
        else:
            for k, v in record.items():
                setattr(existing, k, v)

    db.flush()
    pruned_suffix = f", pruned {pruned} orphan(s)" if pruned else ""
    sentby_count = sum(1 for p in owned if p.name.startswith(SENTBY_PREFIX))
    private_count = len(owned) - sentby_count
    print(
        f"    ✓ Upserted {private_count} private + {sentby_count} shared-by-you "
        f"file(s) + {len(SEED_CURATED_SPACES)} curated space(s){pruned_suffix}"
    )
