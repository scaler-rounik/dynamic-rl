"""Seed SEC Edgar financial statement workbooks.

Creates one workbook per quarter (2009q1-2025q4), each with two sheets:
Company Submissions (from sub.txt) and Financial Numbers (from num.txt).
Only quarters with downloaded data files are seeded.
"""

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

SEC_DIR = SEED_DIR / "sec_edgar"

# All quarters from 2009q1 to 2025q4
SEC_QUARTERS: list[tuple[int, int]] = [
    (year, quarter)
    for year in range(2009, 2026)
    for quarter in range(1, 5)
]

# Column mapping for sub.txt
SUB_COLUMNS: list[str] = [
    "name", "cik", "sic", "form", "period", "filed",
    "countryba", "stprba", "cityba", "fye", "fy", "fp",
]
SUB_DISPLAY_HEADERS: list[str] = [
    "Company Name", "CIK", "SIC Code", "Form Type",
    "Period", "Filed Date", "Country", "State",
    "City", "Fiscal Year End", "Fiscal Year", "Fiscal Period",
]
NUM_DISPLAY_HEADERS: list[str] = [
    "Filing ID", "Financial Tag", "Standard",
    "Date", "Quarters", "Unit", "Value",
]


def _parse_sub_file(filepath: Path) -> list[list[Any]]:
    """Parse sub.txt and return mapped rows."""
    rows: list[list[Any]] = []
    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.reader(f, delimiter="\t")
        headers_raw: list[str] = next(reader)
        col_map: dict[str, int | None] = {col: None for col in SUB_COLUMNS}
        for i, h in enumerate(headers_raw):
            if h in col_map:
                col_map[h] = i

        for row in reader:
            if len(rows) >= MAX_ROWS:
                break
            mapped: list[Any] = []
            for key in SUB_COLUMNS:
                idx: int | None = col_map[key]
                val: Any = row[idx] if idx is not None and idx < len(row) else ""
                if key in ("cik", "sic", "fy") and isinstance(val, str) and val.strip():
                    try:
                        val = int(val)
                    except ValueError:
                        pass
                mapped.append(val)
            rows.append(mapped)
    return rows


def _parse_num_file(filepath: Path) -> list[list[Any]]:
    """Parse num.txt and return mapped rows."""
    rows: list[list[Any]] = []
    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.reader(f, delimiter="\t")
        next(reader)  # skip header
        for row in reader:
            if len(rows) >= MAX_ROWS:
                break
            if len(row) < 9:
                continue
            val: Any = row[8].strip() if row[8] else ""
            try:
                val = float(val) if val else ""
            except ValueError:
                pass
            rows.append([row[0], row[1], row[2], row[3], row[4], row[5], val])
    return rows


def _seed_single_quarter(
    db: Session,
    year: int,
    quarter: int,
    header_fmt: str,
) -> str | None:
    """Create a single SEC Edgar workbook for one quarter. Returns wb_id or None."""
    qstr: str = f"{year}q{quarter}"
    wb_id: str = deterministic_id("workbook", "sec_edgar", qstr)

    wb = create_workbook(
        db, wb_id, f"SEC Edgar - Financial Statements {qstr.upper()}"
    )
    if wb is None:
        return None  # Already exists

    # Sheet 1: Company Submissions
    sub_sheet_id: str = deterministic_id("sheet", "sec_edgar", qstr, "Company Submissions")
    sub_sheet = create_sheet(db, sub_sheet_id, wb_id, "Company Submissions", 0)
    wb.active_sheet_id = sub_sheet.id

    sub_file: Path = SEC_DIR / f"{qstr}_sub.txt"
    if sub_file.exists():
        rows: list[list[Any]] = _parse_sub_file(sub_file)
        count: int = add_cells_bulk(db, sub_sheet.id, SUB_DISPLAY_HEADERS, rows, header_fmt)
        auto_fit_column_widths(db, sub_sheet.id, SUB_DISPLAY_HEADERS, rows)
        print(f"      Company Submissions: {count} cells ({len(rows)} rows)")

    # Sheet 2: Financial Numbers
    num_sheet_id: str = deterministic_id("sheet", "sec_edgar", qstr, "Financial Numbers")
    create_sheet(db, num_sheet_id, wb_id, "Financial Numbers", 1)

    num_file: Path = SEC_DIR / f"{qstr}_num.txt"
    if num_file.exists():
        rows = _parse_num_file(num_file)
        count = add_cells_bulk(db, num_sheet_id, NUM_DISPLAY_HEADERS, rows, header_fmt)
        auto_fit_column_widths(db, num_sheet_id, NUM_DISPLAY_HEADERS, rows)
        print(f"      Financial Numbers: {count} cells ({len(rows)} rows)")

    db.flush()
    return wb_id


def seed_sec_edgar(db: Session) -> int:
    """Seed all SEC Edgar quarter workbooks. Returns count of new workbooks."""
    print("  → Seeding SEC Edgar workbooks...")

    if not SEC_DIR.exists():
        # Fallback: check for old flat files (single quarter)
        old_sub: Path = SEED_DIR / "sec_edgar_sub.txt"
        old_num: Path = SEED_DIR / "sec_edgar_num.txt"
        if old_sub.exists() or old_num.exists():
            return _seed_legacy_sec_edgar(db)
        print("    ⚠ No SEC Edgar data found, skipping")
        return 0

    header_fmt: str = ensure_header_format(db)
    created: int = 0

    for year, quarter in SEC_QUARTERS:
        qstr: str = f"{year}q{quarter}"
        sub_file: Path = SEC_DIR / f"{qstr}_sub.txt"
        num_file: Path = SEC_DIR / f"{qstr}_num.txt"

        if not sub_file.exists() and not num_file.exists():
            continue  # No data for this quarter

        result: str | None = _seed_single_quarter(db, year, quarter, header_fmt)
        if result is not None:
            created += 1
            print(f"    ✓ {qstr.upper()}: {result}")

    print(f"  → SEC Edgar: {created} new workbooks created")
    return created


def _seed_legacy_sec_edgar(db: Session) -> int:
    """Seed from old flat file format (single workbook). Backward compatible."""
    wb_id: str = deterministic_id("workbook", "sec_edgar", "2024q4")
    wb = create_workbook(db, wb_id, "SEC Edgar - Financial Statements Q4 2024")
    if wb is None:
        print("    ✓ Legacy SEC Edgar workbook already exists, skipping")
        return 0

    header_fmt: str = ensure_header_format(db)

    # Sheet 1: Company Submissions
    sub_sheet_id: str = deterministic_id("sheet", "sec_edgar", "2024q4", "Company Submissions")
    sub_sheet = create_sheet(db, sub_sheet_id, wb_id, "Company Submissions", 0)
    wb.active_sheet_id = sub_sheet.id

    sub_file: Path = SEED_DIR / "sec_edgar_sub.txt"
    if sub_file.exists():
        rows: list[list[Any]] = _parse_sub_file(sub_file)
        count: int = add_cells_bulk(db, sub_sheet.id, SUB_DISPLAY_HEADERS, rows, header_fmt)
        auto_fit_column_widths(db, sub_sheet.id, SUB_DISPLAY_HEADERS, rows)
        print(f"      Company Submissions: {count} cells ({len(rows)} rows)")

    # Sheet 2: Financial Numbers
    num_sheet_id: str = deterministic_id("sheet", "sec_edgar", "2024q4", "Financial Numbers")
    create_sheet(db, num_sheet_id, wb_id, "Financial Numbers", 1)

    num_file: Path = SEED_DIR / "sec_edgar_num.txt"
    if num_file.exists():
        rows = _parse_num_file(num_file)
        count = add_cells_bulk(db, num_sheet_id, NUM_DISPLAY_HEADERS, rows, header_fmt)
        auto_fit_column_widths(db, num_sheet_id, NUM_DISPLAY_HEADERS, rows)
        print(f"      Financial Numbers: {count} cells ({len(rows)} rows)")

    db.flush()
    print(f"    ✓ Legacy SEC Edgar workbook: {wb_id}")
    return 1
