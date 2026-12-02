"""Helpers for resolving stored file paths.

We persist file blobs under two physical directories:

* ``backend/data/seed_uploads/`` — committed seed pool. Bytes for the
  baseline curated PDFs/PNGs live here so they exist on every clone
  alongside the committed ``data.db``. Always under ``APP_ROOT``.
* ``backend/data/uploads/`` — runtime uploads (gitignored). Bytes a user
  drops in at runtime land here. **Path is configurable** via
  ``settings.runtime_upload_dir`` so the standalone DMG can redirect
  writes to ``~/Library/Application Support/<bundle>/data/uploads``
  (the .app bundle itself sits on a read-only DMG volume).

To keep ``data.db`` portable across machines, ``UploadedFile.storage_path``
is stored as a logical relative path (``"backend/data/seed_uploads/<id>"``
or ``"backend/data/uploads/<id>"``). Reads go through ``resolve_storage_path``
which maps the ``backend/data/uploads/`` prefix to the configured runtime
directory — meaning DB rows written by a dev-tree install keep resolving
on a standalone DMG install and vice versa. Legacy rows that hold an
absolute path keep working too.
"""

from __future__ import annotations

from pathlib import Path

from app.config import APP_ROOT, settings


SEED_UPLOAD_DIR = APP_ROOT / "backend" / "data" / "seed_uploads"
# Logical prefix stored in DB rows for runtime-uploaded blobs. The
# physical location is `settings.runtime_upload_dir`, which may live
# outside APP_ROOT (e.g. Application Support in the DMG build).
RUNTIME_UPLOAD_REL_PREFIX = "backend/data/uploads/"
# Logical prefix for committed seed-pool blobs. Endpoints that rewrite
# bytes in place (convert, delete_pages) must check this and divert to a
# runtime path — overwriting seed_uploads/ would mutate a tracked file
# and break every subsequent reset.
SEED_UPLOAD_REL_PREFIX = "backend/data/seed_uploads/"


def is_seed_storage(stored: str) -> bool:
    """True when ``stored`` points at the committed seed pool.

    Mutating these on disk corrupts the repo's seed fixtures, so write
    endpoints divert to a runtime path before touching bytes.
    """
    normalised = stored.replace("\\", "/")
    return normalised.startswith(SEED_UPLOAD_REL_PREFIX)


def _runtime_upload_dir() -> Path:
    """Current runtime upload directory (re-read so tests can mutate settings)."""
    return settings.runtime_upload_dir


# Back-compat alias — some callers import RUNTIME_UPLOAD_DIR directly.
# Resolves to the configured path at import time. Tests that mutate
# `settings.runtime_upload_dir` mid-run should prefer `runtime_upload_path()`.
RUNTIME_UPLOAD_DIR = _runtime_upload_dir()


def runtime_upload_path(file_id: str) -> Path:
    """Absolute path where a runtime-uploaded file's bytes will live."""
    return _runtime_upload_dir() / file_id


def seed_upload_path(file_id: str) -> Path:
    """Absolute path where a seeded file's bytes live."""
    return SEED_UPLOAD_DIR / file_id


def to_relative_storage_path(absolute_path: Path) -> str:
    """Return the canonical logical form of ``absolute_path`` for DB storage.

    Paths under the configured runtime upload dir are stored as
    ``backend/data/uploads/<basename>`` regardless of where the dir
    physically lives — keeps DB rows portable between dev tree (in-repo)
    and standalone DMG (Application Support) installs. Paths under
    APP_ROOT fall through to the historical relative form. Anything
    else (defensive) stays absolute.
    """
    runtime_dir = _runtime_upload_dir()
    try:
        rel = absolute_path.relative_to(runtime_dir)
        return f"{RUNTIME_UPLOAD_REL_PREFIX}{rel.as_posix()}"
    except ValueError:
        pass
    try:
        return str(absolute_path.relative_to(APP_ROOT))
    except ValueError:
        return str(absolute_path)


def resolve_storage_path(stored: str) -> Path:
    """Turn the value persisted on ``UploadedFile.storage_path`` into an
    absolute filesystem path.

    Maps the ``backend/data/uploads/`` logical prefix to the configured
    runtime upload directory so rows survive across the dev-tree ↔
    standalone-DMG split. Accepts:

    * Logical relative form (``backend/data/uploads/<id>`` /
      ``backend/data/seed_uploads/<id>``) — preferred.
    * APP_ROOT-relative form (legacy / non-uploads paths).
    * Absolute form (very old rows).
    """
    # Normalize OS-native separators to POSIX for the prefix compare —
    # older Windows rows may have stored backslashes.
    normalised = stored.replace("\\", "/")
    if normalised.startswith(RUNTIME_UPLOAD_REL_PREFIX):
        tail = normalised[len(RUNTIME_UPLOAD_REL_PREFIX):]
        return _runtime_upload_dir() / tail
    p = Path(stored)
    if p.is_absolute():
        return p
    return APP_ROOT / p
