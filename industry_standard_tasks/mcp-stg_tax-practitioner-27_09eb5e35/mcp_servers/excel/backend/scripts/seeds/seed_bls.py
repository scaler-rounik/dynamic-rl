"""Seed BLS (Bureau of Labor Statistics) workbooks.

Creates up to 12 workbooks, one per BLS data category, each with up to 3 sheets
for different data series within that category.
Only categories with downloaded data files are seeded.
"""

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

BLS_DIR = SEED_DIR / "bls"

# BLS category configurations: (code, title, [(series_id, sheet_name, value_header)])
BLS_CATEGORIES: list[tuple[str, str, list[tuple[str, str, str]]]] = [
    ("ln", "BLS - Labor Force Statistics", [
        ("LNS14000000", "Unemployment Rate", "Rate (%)"),
        ("LNS11300000", "Labor Force Participation", "Participation Rate (%)"),
        ("LNS12300000", "Employment-Population Ratio", "Ratio (%)"),
    ]),
    ("cu", "BLS - Consumer Price Index (CPI)", [
        ("CUUR0000SA0", "CPI All Items", "Index"),
        ("CUUR0000SAF1", "CPI Food", "Index"),
        ("CUUR0000SACE", "CPI Energy", "Index"),
    ]),
    ("ce", "BLS - Employment Situation (CES)", [
        ("CES0000000001", "Total Nonfarm", "Employees (thousands)"),
        ("CES0500000001", "Total Private", "Employees (thousands)"),
        ("CES3000000001", "Manufacturing", "Employees (thousands)"),
    ]),
    ("la", "BLS - Local Area Unemployment", [
        ("LAUST000000000000003", "National", "Rate (%)"),
        ("LAUST060000000000003", "California", "Rate (%)"),
        ("LAUST360000000000003", "New York", "Rate (%)"),
    ]),
    ("jt", "BLS - Job Openings (JOLTS)", [
        ("JTS000000000000000JOL", "Total Nonfarm Openings", "Level (thousands)"),
        ("JTS000000000000000HIR", "Hires", "Level (thousands)"),
        ("JTS000000000000000TSL", "Separations", "Level (thousands)"),
    ]),
    ("ap", "BLS - Average Prices", [
        ("APU000072610", "Electricity per KWH", "Price ($)"),
        ("APU000074714", "Gasoline All Types", "Price ($)"),
        ("APU0000703111", "Ground Beef", "Price ($)"),
    ]),
    ("ei", "BLS - Import/Export Price Indexes", [
        ("EIUIR", "All Imports", "Index"),
        ("EIUXR", "All Exports", "Index"),
        ("EIUIR100", "Petroleum Imports", "Index"),
    ]),
    ("pc", "BLS - Producer Price Index (PPI)", [
        ("PCUOMFG--OMFG--", "Final Demand", "Index"),
        ("PCU------", "Intermediate Demand", "Index"),
        ("PCUGOODS-GOODS-", "Goods", "Index"),
    ]),
    ("pr", "BLS - Productivity & Costs", [
        ("PRS85006092", "Business Sector", "Index (2012=100)"),
        ("PRS88003092", "Nonfarm Business", "Index (2012=100)"),
        ("PRS30006092", "Manufacturing", "Index (2012=100)"),
    ]),
    ("bd", "BLS - Business Employment Dynamics", [
        ("BDS0000000000000000110001LQ5", "Gross Job Gains", "Level (thousands)"),
        ("BDS0000000000000000110002LQ5", "Gross Job Losses", "Level (thousands)"),
        ("BDS0000000000000000110000LQ5", "Net Change", "Level (thousands)"),
    ]),
    ("sm", "BLS - State & Metro Employment", [
        ("SMU00000000000000001", "National", "Employees (thousands)"),
        ("SMU06000000000000001", "California", "Employees (thousands)"),
        ("SMU36000000000000001", "New York", "Employees (thousands)"),
    ]),
    ("wp", "BLS - Wholesale Prices", [
        ("WPU00000000", "All Commodities", "Index"),
        ("WPU01000000", "Farm Products", "Index"),
        ("WPU03000000", "Industrial Commodities", "Index"),
    ]),
]


def _read_bls_series(
    filepath: Path,
    series_id: str,
    max_rows: int = MAX_ROWS,
) -> tuple[list[str], list[list[Any]]]:
    """Read a specific BLS series from the TSV file.

    Filters by series_id. Accepts monthly (M01-M12), quarterly (Q01-Q05),
    and annual (A01) periods. Skips annual averages (M13).
    Returns (headers, rows) where headers adapt to the period type found.
    """
    rows: list[list[Any]] = []
    period_type: str = ""  # "M", "Q", or "A"
    with open(filepath, "r") as f:
        first_line: str = f.readline()
        if not first_line:
            return ["Year", "Period", "Value"], rows
        for line in f:
            parts = line.strip().split("\t")
            if len(parts) < 4:
                continue
            sid: str = parts[0].strip()
            if sid != series_id:
                continue
            year_str: str = parts[1].strip()
            period: str = parts[2].strip()
            value_str: str = parts[3].strip()
            # Skip annual averages (M13)
            if period == "M13":
                continue
            # Accept M (monthly), Q (quarterly), A (annual), S (semi-annual)
            if not (period.startswith("M") or period.startswith("Q")
                    or period.startswith("A") or period.startswith("S")):
                continue
            try:
                year: int = int(year_str)
                period_num: int = int(period[1:])
                value: float = float(value_str)
            except ValueError:
                continue
            if not period_type:
                period_type = period[0]
            rows.append([year, period_num, value])
            if len(rows) >= max_rows:
                break

    # Adapt headers to period type
    period_labels: dict[str, str] = {
        "M": "Month", "Q": "Quarter", "A": "Year", "S": "Half",
    }
    period_header: str = period_labels.get(period_type, "Period")
    return ["Year", period_header, "Value"], rows


def _discover_series(filepath: Path, count: int = 3) -> list[str]:
    """Discover the first N unique series IDs in a BLS data file."""
    seen: list[str] = []
    with open(filepath, "r") as f:
        first_line: str = f.readline()
        if not first_line:
            return seen  # empty file
        for line in f:
            parts = line.strip().split("\t")
            if len(parts) < 4:
                continue
            sid: str = parts[0].strip()
            if sid not in seen:
                seen.append(sid)
                if len(seen) >= count:
                    break
    return seen


def _seed_bls_category(
    db: Session,
    code: str,
    title: str,
    series_config: list[tuple[str, str, str]],
    header_fmt: str,
) -> str | None:
    """Create a single BLS workbook for one category. Returns wb_id or None."""
    wb_id: str = deterministic_id("workbook", "bls", code)
    wb = create_workbook(db, wb_id, title)
    if wb is None:
        return None  # Already exists

    data_file: Path = BLS_DIR / f"{code}.data.tsv"
    if not data_file.exists():
        # Also check old flat location for ln (backward compat)
        if code == "ln":
            data_file = SEED_DIR / "bls_labor_force.tsv"
        if not data_file.exists():
            sheet_id: str = deterministic_id("sheet", "bls", code, "Sheet1")
            sheet = create_sheet(db, sheet_id, wb_id, "Sheet1", 0)
            wb.active_sheet_id = sheet.id
            return wb_id

    # Try configured series first; fall back to auto-discovery
    available_series: list[tuple[str, str, str]] = []
    for series_id, sheet_name, value_header in series_config:
        _, test_rows = _read_bls_series(data_file, series_id, max_rows=5)
        if test_rows:
            available_series.append((series_id, sheet_name, value_header))

    # Fallback: discover series from file if none of the configured ones were found
    if not available_series:
        discovered: list[str] = _discover_series(data_file, count=3)
        for sid in discovered:
            available_series.append((sid, sid, "Value"))

    if not available_series:
        sheet_id = deterministic_id("sheet", "bls", code, "Sheet1")
        sheet = create_sheet(db, sheet_id, wb_id, "Sheet1", 0)
        wb.active_sheet_id = sheet.id
        return wb_id

    for sheet_idx, (series_id, sheet_name, value_header) in enumerate(available_series):
        sheet_id = deterministic_id("sheet", "bls", code, sheet_name)
        sheet = create_sheet(db, sheet_id, wb_id, sheet_name, sheet_idx)

        if sheet_idx == 0:
            wb.active_sheet_id = sheet.id

        base_headers, rows = _read_bls_series(data_file, series_id)
        # Use configured value_header for the 3rd column if it's not generic
        display_headers: list[str] = [
            base_headers[0], base_headers[1],
            value_header if value_header != "Value" else base_headers[2],
        ]
        count: int = add_cells_bulk(db, sheet.id, display_headers, rows, header_fmt)
        auto_fit_column_widths(db, sheet.id, display_headers, rows)
        print(f"      {sheet_name}: {count} cells ({len(rows)} rows)")

    db.flush()
    return wb_id


def seed_bls(db: Session) -> int:
    """Seed all BLS category workbooks. Returns count of new workbooks."""
    print("  → Seeding BLS workbooks...")

    header_fmt: str = ensure_header_format(db)
    created: int = 0

    for code, title, series_config in BLS_CATEGORIES:
        data_file: Path = BLS_DIR / f"{code}.data.tsv"
        # Also check old flat location for backward compat
        old_file: Path = SEED_DIR / "bls_labor_force.tsv"
        if not data_file.exists() and not (code == "ln" and old_file.exists()):
            continue

        result: str | None = _seed_bls_category(
            db, code, title, series_config, header_fmt
        )
        if result is not None:
            created += 1
            print(f"    ✓ {title}: {result}")

    print(f"  → BLS: {created} new workbooks created")
    return created
