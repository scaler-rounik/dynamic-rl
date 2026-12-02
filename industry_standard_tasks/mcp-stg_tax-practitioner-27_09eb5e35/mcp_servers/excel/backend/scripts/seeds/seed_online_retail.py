"""Seed Online Retail II workbook from CSV files."""

import csv
from pathlib import Path
from typing import Any

from scripts.seeds.seed_common import (
    MAX_ROWS,
    SEED_DIR,
    add_cells_bulk,
    auto_fit_column_widths,
    create_sheet,
    create_workbook,
    deterministic_id,
    ensure_header_format,
)
from sqlalchemy.orm import Session

RETAIL_DIR = SEED_DIR / "online_retail"


def seed_online_retail(db: Session) -> int:
    """Seed Online Retail II workbook. Returns 1 if created, 0 if skipped."""
    print("  → Seeding Online Retail workbook...")

    wb_id: str = deterministic_id("workbook", "online_retail", "sales")
    wb = create_workbook(db, wb_id, "Online Retail II - Sales Data")
    if wb is None:
        print("    ✓ Online Retail workbook already exists, skipping")
        return 0

    header_fmt: str = ensure_header_format(db)

    # Look in new subdirectory first, then fall back to old flat location
    csv_files: list[Path] = sorted(RETAIL_DIR.glob("*.csv"))
    if not csv_files:
        csv_files = sorted(SEED_DIR.glob("online_retail_*.csv"))

    if not csv_files:
        print("    ⚠ No online retail CSV files found, creating empty sheet")
        sheet_id: str = deterministic_id("sheet", "online_retail", "Sheet1")
        sheet = create_sheet(db, sheet_id, wb_id, "Sheet1", 0)
        wb.active_sheet_id = sheet.id
        return 1

    for sheet_idx, csv_path in enumerate(csv_files):
        sheet_name: str = (
            csv_path.stem
            .replace("online_retail_", "")
            .replace("Year_", "Year ")
            .replace("_", "-")
        )
        sheet_id = deterministic_id("sheet", "online_retail", sheet_name)
        sheet = create_sheet(db, sheet_id, wb_id, sheet_name, sheet_idx)

        if sheet_idx == 0:
            wb.active_sheet_id = sheet.id

        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.reader(f)
            try:
                headers: list[str] = next(reader)
            except StopIteration:
                continue  # skip empty file
            rows: list[list[Any]] = []
            for row in reader:
                if len(rows) >= MAX_ROWS:
                    break
                typed_row: list[Any] = []
                for col_idx, val in enumerate(row):
                    # Convert numeric columns: Quantity=3, Price=5, Customer ID=6
                    if col_idx in (3, 5, 6) and val.strip():
                        try:
                            typed_row.append(
                                float(val) if "." in val else int(val)
                            )
                            continue
                        except ValueError:
                            pass
                    typed_row.append(val)
                rows.append(typed_row)

            count: int = add_cells_bulk(db, sheet.id, headers, rows, header_fmt)
            auto_fit_column_widths(db, sheet.id, headers, rows)
            print(f"    ✓ {sheet_name}: {count} cells ({len(rows)} rows)")

    db.flush()
    print(f"    ✓ Online Retail workbook: {wb_id}")
    return 1
