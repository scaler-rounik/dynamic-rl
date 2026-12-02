"""Seed the Spreadsheet Imports table from the bundled CSV files.

Reads every ``taxjar_import*.csv`` in ``backend/data/csv_imports`` and creates
one ``CsvImport`` row per file. Each file is analyzed via
``app.services.csv_import_files.analyze_csv``: "Imported Transactions" is the
count of unique ``transaction_id`` values among valid rows, "Failed Rows" is the
count of rows with an unrecognized exemption_type, and files that are wholly
unusable are marked ``failed`` (both counts null → shown as a dash).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from app.models import CsvImport
from app.models.enums import CsvImportStatus
from app.services.csv_import_files import CSV_DIR, analyze_csv


# The original import sits at the top of the list; variations follow it.
# Fixed base timestamp keeps ordering deterministic across reseeds.
_BASE_CREATED_AT = datetime(2026, 7, 16, 10, 0, 0)
_BASE_ID = 961134


def _ordered_files() -> list[Path]:
    """taxjar_import.csv first, then taxjar_import_01..10.csv in order."""
    original = CSV_DIR / "taxjar_import.csv"
    variations = sorted(CSV_DIR.glob("taxjar_import_*.csv"))
    files = []
    if original.exists():
        files.append(original)
    files.extend(variations)
    return files


def seed_csv_imports(db) -> None:
    """Create one CsvImport row per bundled CSV file."""
    print("  → Seeding Spreadsheet (CSV) Imports...")

    files = _ordered_files()
    if not files:
        # The fixtures are committed under CSV_DIR, so an empty result means a
        # broken checkout/deploy. Fail loudly rather than silently seeding zero
        # rows (which would leave the imports page empty and untestable).
        raise FileNotFoundError(
            f"No taxjar_import*.csv fixtures found in {CSV_DIR}. "
            "These files are required for CSV import seeding."
        )

    # Idempotent: skip rows that already exist so a plain `scripts/seed.py`
    # (without --reset) can be rerun against a populated DB without hitting
    # fixed-primary-key conflicts. `pnpm reset` clears the table first, so it
    # always re-inserts fresh rows.
    existing_ids = {row_id for (row_id,) in db.query(CsvImport.id).all()}
    existing_names = {name for (name,) in db.query(CsvImport.filename).all()}

    created = 0
    skipped = 0
    for index, csv_path in enumerate(files):
        csv_id = _BASE_ID - index
        if csv_id in existing_ids or csv_path.name in existing_names:
            skipped += 1
            print(f"    • {csv_path.name}: already present, skipping")
            continue
        status, imported, failed = analyze_csv(csv_path)
        record = CsvImport(
            id=csv_id,
            filename=csv_path.name,
            imported_transactions=imported,
            failed_rows=failed,
            status=CsvImportStatus(status),
            # Newest first: original gets the latest timestamp.
            created_at=_BASE_CREATED_AT - timedelta(minutes=index),
        )
        db.add(record)
        created += 1
        print(f"    • {csv_path.name}: status={status} imported={imported} failed={failed}")

    db.flush()
    print(f"    ✓ Created {created} spreadsheet import rows ({skipped} already present)")
