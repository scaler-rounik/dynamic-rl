"""Shared helpers for seed data generation.

Provides deterministic UUID generation, bulk cell creation,
column width setting, and header format management.
"""

import csv
import hashlib
import json
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from app.models import Cell, CellFormat, ColMetadata, RowMetadata, Sheet, Workbook
from app.utils.cell_utils import calculate_content_hash
from sqlalchemy.orm import Session

# Fixed namespace for deterministic UUIDs
SEED_NAMESPACE = uuid.UUID("a1b2c3d4-e5f6-7890-abcd-ef1234567890")

# Fixed base timestamp for all seed data (March 20, 2026 10:00 UTC)
SEED_TIMESTAMP = datetime(2026, 3, 20, 10, 0, 0)

# Counter to stagger workbook timestamps so each has a unique "last opened" date
_workbook_counter: int = 0

# Deterministic offsets (in hours) from the base timestamp.
# Gives a natural spread: today, yesterday, a few days ago, last week, etc.
_OFFSETS_HOURS: list[int] = [
    0, 1, 3, 6,          # today
    24, 30,               # yesterday
    48, 72,               # 2-3 days ago
    120, 168,             # 5 days, 1 week
    240, 336,             # 10 days, 2 weeks
    504, 720,             # 3 weeks, 1 month
]


def next_seed_timestamp() -> datetime:
    """Return a staggered timestamp for each seeded workbook.

    Deterministic within a single seed run (same ordering = same offsets).
    """
    global _workbook_counter
    idx = _workbook_counter
    if idx < len(_OFFSETS_HOURS):
        hours = _OFFSETS_HOURS[idx]
    else:
        # Beyond the table: each extra workbook adds 30 more days
        hours = _OFFSETS_HOURS[-1] + (idx - len(_OFFSETS_HOURS) + 1) * 720
    _workbook_counter += 1
    return SEED_TIMESTAMP - timedelta(hours=hours)

# Base directory for seed data files
SEED_DIR = Path(__file__).resolve().parents[3] / "frontend" / "public" / "seed"

# Max rows per sheet
MAX_ROWS = 500

# Flush interval for bulk inserts
FLUSH_INTERVAL = 200


def deterministic_id(entity_type: str, *parts: str) -> str:
    """Generate a deterministic UUID5 from entity type and identifying parts."""
    key: str = f"{entity_type}:{':'.join(parts)}"
    return str(uuid.uuid5(SEED_NAMESPACE, key))


def make_format_hash(fmt: dict[str, Any]) -> str:
    """Create a content-addressable hash for a format dict."""
    return hashlib.sha256(json.dumps(fmt, sort_keys=True).encode()).hexdigest()


def ensure_header_format(db: Session) -> str:
    """Create a bold header format if it doesn't exist. Returns format hash."""
    fmt: dict[str, Any] = {
        "font": {"bold": True, "size": 11, "name": "Aptos Narrow"},
        "fill": {"type": "solid", "color": "#E2EFDA"},
        "alignment": {"horizontal": "center"},
    }
    fmt_hash: str = make_format_hash(fmt)
    existing: CellFormat | None = (
        db.query(CellFormat).filter(CellFormat.format_hash == fmt_hash).first()
    )
    if not existing:
        cf = CellFormat(format_hash=fmt_hash, format_data=json.dumps(fmt))
        db.add(cf)
        db.flush()
    return fmt_hash


def add_cells_bulk(
    db: Session,
    sheet_id: str,
    headers: list[str],
    rows: list[list[Any]],
    header_format_hash: str | None = None,
) -> int:
    """Add header row + data rows as Cell objects. Returns cell count."""
    count: int = 0

    # Header row
    for col_idx, header in enumerate(headers):
        cell = Cell(
            sheet_id=sheet_id,
            row=0,
            col=col_idx,
            value=str(header),
            data_type="string",
            content_hash=calculate_content_hash(str(header), None),
            format_hash=header_format_hash,
            updated_at=SEED_TIMESTAMP,
        )
        db.add(cell)
        count += 1

    # Data rows
    for row_idx, row_data in enumerate(rows):
        for col_idx, value in enumerate(row_data):
            if value is None or (isinstance(value, str) and value.strip() == ""):
                continue
            str_val: str = str(value)
            data_type: str = "string"
            if isinstance(value, bool):
                data_type = "boolean"
            elif isinstance(value, (int, float)):
                data_type = "number"

            cell = Cell(
                sheet_id=sheet_id,
                row=row_idx + 1,
                col=col_idx,
                value=str_val,
                data_type=data_type,
                content_hash=calculate_content_hash(str_val, None),
                updated_at=SEED_TIMESTAMP,
            )
            db.add(cell)
            count += 1

        if (row_idx + 1) % FLUSH_INTERVAL == 0:
            db.flush()

    db.flush()
    return count


def set_column_widths(db: Session, sheet_id: str, widths: list[int]) -> None:
    """Set column widths for a sheet via ColMetadata."""
    for col_idx, width in enumerate(widths):
        col_meta = ColMetadata(
            sheet_id=sheet_id,
            col=col_idx,
            width=width,
            is_hidden=False,
        )
        db.add(col_meta)
    db.flush()


# Approximate character width in pixels (Aptos Narrow ~7px per char at 11pt)
_CHAR_WIDTH_PX = 7
_MIN_COL_WIDTH = 50
_MAX_COL_WIDTH = 350  # Cap width; columns exceeding this get text wrap
_COL_PADDING = 16  # padding on both sides


def _ensure_wrap_format(db: Session) -> str:
    """Create a wrap-text cell format if it doesn't exist. Returns format hash."""
    fmt: dict[str, Any] = {
        "wrap_text": True,
    }
    fmt_hash: str = make_format_hash(fmt)
    existing: CellFormat | None = (
        db.query(CellFormat).filter(CellFormat.format_hash == fmt_hash).first()
    )
    if not existing:
        cf = CellFormat(format_hash=fmt_hash, format_data=json.dumps(fmt))
        db.add(cf)
        db.flush()
    return fmt_hash


def auto_fit_column_widths(
    db: Session,
    sheet_id: str,
    headers: list[str],
    rows: list[list[Any]],
    min_widths: list[int] | None = None,
) -> None:
    """Calculate and set column widths based on actual cell content.

    Scans all data rows. Columns whose content exceeds _MAX_COL_WIDTH
    get capped and their cells receive wrap-text formatting.
    """
    num_cols: int = len(headers)
    max_chars: list[int] = [len(h) for h in headers]

    for row_data in rows:
        for col_idx, value in enumerate(row_data):
            if col_idx >= num_cols:
                break
            if value is None:
                continue
            char_count: int = len(str(value))
            if char_count > max_chars[col_idx]:
                max_chars[col_idx] = char_count

    wrap_cols: set[int] = set()
    col_widths: list[int] = []
    for col_idx in range(num_cols):
        natural_width: int = max_chars[col_idx] * _CHAR_WIDTH_PX + _COL_PADDING
        if min_widths and col_idx < len(min_widths):
            natural_width = max(natural_width, min_widths[col_idx])
        width: int = max(_MIN_COL_WIDTH, min(_MAX_COL_WIDTH, natural_width))
        if natural_width > _MAX_COL_WIDTH:
            wrap_cols.add(col_idx)
        col_widths.append(width)
        col_meta = ColMetadata(
            sheet_id=sheet_id,
            col=col_idx,
            width=width,
            is_hidden=False,
        )
        db.add(col_meta)
    db.flush()

    # Apply wrap-text format and calculate row heights for wrapped columns
    if wrap_cols:
        wrap_hash: str = _ensure_wrap_format(db)
        db.query(Cell).filter(
            Cell.sheet_id == sheet_id,
            Cell.col.in_(wrap_cols),
            Cell.row > 0,  # skip header row
        ).update({Cell.format_hash: wrap_hash}, synchronize_session=False)
        db.flush()

        # Calculate row heights: for each row, find the tallest wrapped cell
        default_row_height: int = 21
        line_height: int = 18  # pixels per line of text
        row_heights: dict[int, int] = {}
        for row_idx, row_data in enumerate(rows):
            data_row: int = row_idx + 1  # row 0 is header
            for col_idx in wrap_cols:
                if col_idx >= len(row_data):
                    continue
                value = row_data[col_idx]
                if value is None:
                    continue
                text_width_px: int = len(str(value)) * _CHAR_WIDTH_PX
                col_w: int = col_widths[col_idx] - _COL_PADDING
                if col_w <= 0:
                    col_w = 1
                num_lines: int = max(1, (text_width_px + col_w - 1) // col_w)
                needed_height: int = num_lines * line_height + 4  # 4px padding
                if needed_height > row_heights.get(data_row, default_row_height):
                    row_heights[data_row] = needed_height

        for row_num, height in row_heights.items():
            rm = RowMetadata(
                sheet_id=sheet_id,
                row=row_num,
                height=height,
                is_hidden=False,
            )
            db.add(rm)
        db.flush()


def create_workbook(
    db: Session,
    wb_id: str,
    title: str,
    owner_id: int = 1,
) -> Workbook | None:
    """Create a workbook with deterministic ID. Returns None if already exists."""
    existing: Workbook | None = (
        db.query(Workbook).filter(Workbook.id == wb_id).first()
    )
    if existing:
        return None

    ts = next_seed_timestamp()
    wb = Workbook(
        id=wb_id,
        title=title,
        owner_id=owner_id,
        created_at=ts,
        updated_at=ts,
        last_accessed_at=ts,
    )
    db.add(wb)
    db.flush()
    return wb


def create_sheet(
    db: Session,
    sheet_id: str,
    workbook_id: str,
    name: str,
    sheet_index: int,
) -> Sheet:
    """Create a sheet with deterministic ID."""
    sheet = Sheet(
        id=sheet_id,
        workbook_id=workbook_id,
        name=name,
        sheet_index=sheet_index,
    )
    db.add(sheet)
    db.flush()
    return sheet


def read_tsv_file(filepath: Path, max_rows: int = MAX_ROWS) -> tuple[list[str], list[list[str]]]:
    """Read a TSV file and return (headers, rows). Generic reader."""
    headers: list[str] = []
    rows: list[list[str]] = []
    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.reader(f, delimiter="\t")
        try:
            headers = next(reader)
        except StopIteration:
            return headers, rows
        for row in reader:
            if len(rows) >= max_rows:
                break
            rows.append(row)
    return headers, rows
