"""Per-transaction tax-variance computation, shared by the summary (Transaction
Insights counts) and transactions (variance drill-down) APIs.

Single source of truth so the Insights card count exactly equals the number of
rows a "View transactions" drill-down opens. Both read the same completed CSV
imports, compute each transaction's expected tax the same way, and classify it
as over- or under-collected identically.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.models.csv_import import CsvImport
from app.models.enums import CsvImportStatus
from app.models.transaction_override import TransactionExemptionOverride
from app.services.csv_import_files import resolve_source, transactions_from_csv
from app.services.statutory_rates import statutory_rate

# Exemption types with no expected tax (marketplace is remitted by the facilitator;
# wholesale/government/entity/other are exempt sales). Mirrors the summary base.
_NO_EXPECTED_TAX = {"marketplace", "wholesale", "government", "entity", "other"}


def expected_tax(record: dict) -> float:
    """TaxJar's expected tax for one transaction: taxable base × statutory rate.

    Non-taxable sales (marketplace, exempt) expect $0, matching the Expected
    summary view so Insights counts reconcile with the drill-down.
    """
    if record.get("exemption_type", "") in _NO_EXPECTED_TAX:
        return 0.0
    rate = statutory_rate(record["ship_to_state"])
    base = Decimal(str(record["amount"]))
    return float((base * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def load_records(db: Session) -> list[dict]:
    """Every transaction from completed CSV imports, with exemption overrides
    applied and ``tax_expected`` attached to each record."""
    imports = [
        (r.id, r.filename)
        for r in db.query(CsvImport).filter(CsvImport.status == CsvImportStatus.completed)
    ]
    records: list[dict] = []
    for import_id, filename in imports:
        source = resolve_source(filename)
        if source is None or not source.exists():
            continue
        for record in transactions_from_csv(source):
            records.append({**record, "csv_import_id": import_id})

    import_ids = [i for i, _ in imports]
    if import_ids:
        overrides = {
            (o.csv_import_id, o.transaction_external_id): o.exemption_type
            for o in db.query(TransactionExemptionOverride)
            .filter(TransactionExemptionOverride.csv_import_id.in_(import_ids))
            .all()
        }
        for record in records:
            key = (record["csv_import_id"], record["id"])
            if key in overrides:
                record["exemption_type"] = overrides[key]

    for r in records:
        r["tax_expected"] = expected_tax(r)
    return records


def _in_period(record: dict, state: str, start: date, end: date) -> bool:
    if record["ship_to_state"].upper() != state.upper():
        return False
    try:
        d = date.fromisoformat(record["date"][:10])
    except ValueError:
        return False
    return start <= d <= end


class VarianceCounts:
    """Over/under-collected counts and net amounts for a state+period."""

    __slots__ = ("over_count", "under_count", "over_amount", "under_amount", "total")

    def __init__(self) -> None:
        self.over_count = 0
        self.under_count = 0
        self.over_amount = Decimal("0")
        self.under_amount = Decimal("0")
        self.total = 0


def variance_for_period(
    db: Session, state: str, start: date, end: date, records: Optional[list[dict]] = None
) -> VarianceCounts:
    """Classify each in-period transaction as over/under-collected.

    ``over`` = tax_collected > tax_expected; ``under`` = tax_collected < expected.
    Amounts sum the signed differences per bucket. Pass ``records`` to reuse an
    already-loaded set (avoids re-reading CSVs).
    """
    if records is None:
        records = load_records(db)
    counts = VarianceCounts()
    for r in records:
        if not _in_period(r, state, start, end):
            continue
        counts.total += 1
        collected = Decimal(str(r["tax_collected"]))
        expected = Decimal(str(r["tax_expected"]))
        diff = collected - expected
        if diff > 0:
            counts.over_count += 1
            counts.over_amount += diff
        elif diff < 0:
            counts.under_count += 1
            counts.under_amount += diff  # negative
    return counts
