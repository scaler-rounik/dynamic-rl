"""Validation + analysis for the bundled CSV import fixtures.

Shared by the seeder (`scripts/seeds/seed_csv_imports.py`) and the download
endpoint so both agree on what counts as a failed row.

A row is considered *failed* when its ``exemption_type`` (the last column) is not
one of the recognized values. Files are classified as:
  - ``completed`` with ``failed_rows == 0``  → every row valid
  - ``completed`` with ``failed_rows > 0``   → some rows have a bad exemption
  - ``failed``   (imported/​failed = ``None``) → the whole file is unusable
"""

from __future__ import annotations

import csv
import io
from functools import lru_cache
from pathlib import Path
from typing import Optional

# backend/app/services/ -> backend/ -> data/csv_imports
CSV_DIR = Path(__file__).resolve().parents[2] / "data" / "csv_imports"

# Recognized exemption_type values (blank is allowed). Anything else fails.
VALID_EXEMPTION_TYPES = {
    "",
    "marketplace",
    "wholesale",
    "government",
    "non_exempt",
    "other",
}

# 0-based index of exemption_type in the v2 template (29 columns).
_EXEMPTION_COL = 28


def resolve_source(filename: str) -> Optional[Path]:
    """Resolve a bundled CSV path, guarding against path traversal.

    Returns the resolved path only if it stays inside ``CSV_DIR`` (so a stored
    filename containing ``../`` or an absolute path can't escape the directory);
    otherwise returns None. Existence is the caller's responsibility.
    """
    candidate = (CSV_DIR / filename).resolve()
    if candidate.is_relative_to(CSV_DIR.resolve()):
        return candidate
    return None


def _read_rows(path: Path) -> list[list[str]]:
    with path.open(newline="") as fh:
        return [row for row in csv.reader(fh) if row]


@lru_cache(maxsize=64)
def _valid_data_rows_cached(
    path_str: str, mtime_ns: int, size: int
) -> tuple[tuple[str, ...], ...]:
    """Memoized non-failed data rows (skips version + header), keyed by file
    identity. Shared by the list and detail parsers so neither re-reads the CSV
    on repeat requests for an unchanged file."""
    path = Path(path_str)
    return tuple(
        tuple(r) for r in _read_rows(path)[2:] if not _row_failed(r)
    )


def _valid_data_rows(path: Path) -> list[list[str]]:
    st = path.stat()
    return [list(r) for r in _valid_data_rows_cached(str(path), st.st_mtime_ns, st.st_size)]


def _row_failed(row: list[str]) -> bool:
    """A data row fails when its exemption_type column is missing/unrecognized."""
    if len(row) <= _EXEMPTION_COL:
        return True
    return row[_EXEMPTION_COL] not in VALID_EXEMPTION_TYPES


def analyze_csv(path: Path) -> tuple[str, Optional[int], Optional[int]]:
    """Classify a CSV file.

    Returns ``(status, imported_transactions, failed_rows)``. For a wholly
    unusable file (every row bad, or no data) returns ``("failed", None, None)``
    so the UI shows a dash for both counts.
    """
    rows = _read_rows(path)
    data = rows[2:]  # skip the version line and the header line
    if not data:
        return ("failed", None, None)

    failed = [r for r in data if _row_failed(r)]
    if len(failed) == len(data):
        return ("failed", None, None)

    valid = [r for r in data if not _row_failed(r)]
    imported = len({r[1] for r in valid if len(r) > 1 and r[1]})
    return ("completed", imported, len(failed))


# Column indices in the v2 template (0-based).
_COL = {
    "provider": 0,
    "transaction_id": 1,
    "transaction_type": 2,
    "transaction_date": 4,
    "to_city": 7,
    "to_state": 8,
    "from_city": 12,
    "from_state": 13,
    "total_shipping": 16,
    "total_handling": 17,
    "total_sales_tax": 18,
    "item_description": 20,
    "item_quantity": 21,
    "item_unit_price": 22,
    "item_discount": 25,
    "exemption_type": 28,
}


def _num(value: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def transactions_from_csv(path: Path) -> list[dict]:
    """Aggregate a CSV's valid rows into per-transaction records.

    Failed rows (bad exemption) are excluded, so only successfully-imported
    transactions are returned. One record per unique transaction_id:

      amount (subtotal) = Σ(unit_price × qty) − Σ(discount) + shipping + handling
      total             = amount + sales_tax     (header-level total_sales_tax)

    Refund rows carry negative amounts in the source, so their records come out
    negative — matching the reference Transactions view.

    Results are memoized per file (keyed by path + mtime + size) so repeated
    requests don't re-parse unchanged CSVs; fresh dict copies are returned so
    callers can filter/sort without touching the cache.
    """
    st = path.stat()
    return [dict(record) for record in _transactions_cached(str(path), st.st_mtime_ns, st.st_size)]


@lru_cache(maxsize=64)
def _transactions_cached(path_str: str, mtime_ns: int, size: int) -> tuple[dict, ...]:
    data = [list(r) for r in _valid_data_rows_cached(path_str, mtime_ns, size)]

    grouped: dict[str, list[list[str]]] = {}
    order: list[str] = []
    for row in data:
        tid = row[_COL["transaction_id"]]
        if tid not in grouped:
            grouped[tid] = []
            order.append(tid)
        grouped[tid].append(row)

    records = []
    for tid in order:
        group = grouped[tid]
        first = group[0]
        shipping = _num(first[_COL["total_shipping"]])
        handling = _num(first[_COL["total_handling"]])
        sales_tax = _num(first[_COL["total_sales_tax"]])
        items_total = sum(
            _num(r[_COL["item_unit_price"]]) * _num(r[_COL["item_quantity"]]) for r in group
        )
        discount = sum(_num(r[_COL["item_discount"]]) for r in group)
        amount = round(items_total - discount + shipping + handling, 2)
        records.append(
            {
                "id": tid,
                "type": first[_COL["transaction_type"]],
                "date": first[_COL["transaction_date"]],
                "ship_to_state": first[_COL["to_state"]],
                "provider": first[_COL["provider"]],
                "exemption_type": first[_COL["exemption_type"]],
                "amount": amount,
                "tax_collected": round(sales_tax, 2),
                "total": round(amount + sales_tax, 2),
            }
        )
    return tuple(records)


def transaction_detail_from_csv(path: Path, transaction_id: str) -> Optional[dict]:
    """Full detail for one transaction: line items + ship-from/to + money breakdown.

    Returns ``None`` when the id isn't found (or all its rows failed). The money
    breakdown mirrors :func:`transactions_from_csv`:

      order_subtotal = Σ(unit_price × qty) − Σ(discount) + shipping + handling
      order_total    = order_subtotal + sales_tax

    Each ``item`` carries ``amount = unit_price × qty`` (pre-discount), matching
    the reference drawer's per-line Amount column; the discount shows as a single
    summary line.
    """
    group = [
        r
        for r in _valid_data_rows(path)
        if len(r) > _COL["transaction_id"] and r[_COL["transaction_id"]] == transaction_id
    ]
    if not group:
        return None

    first = group[0]
    shipping = _num(first[_COL["total_shipping"]])
    handling = _num(first[_COL["total_handling"]])
    sales_tax = _num(first[_COL["total_sales_tax"]])

    items = []
    items_total = 0.0
    discount = 0.0
    for r in group:
        qty = _num(r[_COL["item_quantity"]])
        unit = _num(r[_COL["item_unit_price"]])
        line = round(unit * qty, 2)
        items_total += unit * qty
        discount += _num(r[_COL["item_discount"]])
        items.append(
            {
                "description": r[_COL["item_description"]] or "Item",
                "quantity": qty,
                "unit_price": round(unit, 2),
                "amount": line,
            }
        )

    order_subtotal = round(items_total - discount + shipping + handling, 2)
    order_total = round(order_subtotal + sales_tax, 2)

    return {
        "id": transaction_id,
        "type": first[_COL["transaction_type"]],
        "date": first[_COL["transaction_date"]],
        "provider": first[_COL["provider"]],
        "shipped_from_city": first[_COL["from_city"]],
        "shipped_from_state": first[_COL["from_state"]],
        "shipped_to_city": first[_COL["to_city"]],
        "shipped_to_state": first[_COL["to_state"]],
        "items": items,
        "shipping": round(shipping, 2),
        "handling": round(handling, 2),
        "discount": round(discount, 2),
        "order_subtotal": order_subtotal,
        "sales_tax": round(sales_tax, 2),
        "order_total": order_total,
    }


def failed_rows_csv(path: Path) -> Optional[str]:
    """Return a downloadable CSV (version + header + failed rows), or None.

    Used by the failed-rows download endpoint. Returns None when the file has no
    failed rows.
    """
    rows = _read_rows(path)
    if len(rows) < 2:
        return None
    version_line, header = rows[0], rows[1]
    failed = [r for r in rows[2:] if _row_failed(r)]
    if not failed:
        return None

    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(version_line)
    writer.writerow(header)
    writer.writerows(failed)
    return buffer.getvalue()
