"""
Transactions API
================

Lists transactions derived from the seeded spreadsheet imports. Only
successfully-imported transactions are returned (rows that failed validation are
excluded). Filter by ``csv_import_id`` to see the transactions from a single
spreadsheet — this backs the "Imported Transactions" link on the Spreadsheet
Imports page.

Base URL: ``/api/transactions``
"""

from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.csv_import import CsvImport
from app.models.enums import CsvImportStatus
from app.models.transaction_override import TransactionExemptionOverride
from app.services.csv_import_files import (
    resolve_source,
    transaction_detail_from_csv,
    transactions_from_csv,
)
from app.services.transaction_variance import expected_tax as _expected_tax

router = APIRouter(prefix="/transactions", tags=["transactions"])

# Exemption values that "Mark exempt" may set (marketplace is intentionally
# excluded — those rows aren't editable).
_MARK_EXEMPT_VALUES = {"wholesale", "government", "entity", "non_exempt"}

# Exemption values that render as an empty Exemption cell ("no exemption").
_NO_VISIBLE_EXEMPTION = {"", "non_exempt"}


def _row_editable(exemption: str, tax_collected: float) -> bool:
    """Row-checkbox eligibility, mirroring the frontend `isExemptionEditable`:
    marketplace is never editable; a row with no visible exemption is editable
    only when no sales tax was collected; any other exemption type is editable.
    """
    if exemption == "marketplace":
        return False
    if exemption in _NO_VISIBLE_EXEMPTION:
        return tax_collected == 0
    return True


class TransactionEntry(BaseModel):
    id: str = Field(..., description="Transaction id (e.g. ORD-0001 / REF-0002).")
    csv_import_id: int = Field(..., description="Import this transaction came from.")
    type: str = Field(..., description="Order or Refund.")
    date: str = Field(..., description="Transaction date (ISO 8601).")
    ship_to_state: str = Field(..., description="Destination state code.")
    provider: str = Field(..., description="Source provider recorded in the CSV.")
    exemption_type: str = Field("", description="Exemption type, blank if none.")
    amount: float = Field(..., description="Order subtotal (incl. shipping/handling, less discounts).")
    tax_collected: float = Field(..., description="Sales tax collected.")
    tax_expected: float = Field(..., description="TaxJar's expected tax (taxable × statutory rate).")
    total: float = Field(..., description="Order total (amount + tax).")


class TransactionListResponse(BaseModel):
    transactions: List[TransactionEntry]
    total: int


class TransactionItem(BaseModel):
    description: str = Field(..., description="Line-item name/description.")
    quantity: float = Field(..., description="Quantity ordered.")
    unit_price: float = Field(..., description="Per-unit price.")
    amount: float = Field(..., description="unit_price × quantity (pre-discount).")


class TransactionDetail(BaseModel):
    id: str = Field(..., description="Transaction id (e.g. ORD-0001).")
    type: str = Field(..., description="Order or Refund.")
    date: str = Field(..., description="Order date (ISO 8601).")
    provider: str = Field(..., description="Source provider recorded in the CSV.")
    shipped_from_city: str = Field(..., description="Origin city.")
    shipped_from_state: str = Field(..., description="Origin state code.")
    shipped_to_city: str = Field(..., description="Destination city.")
    shipped_to_state: str = Field(..., description="Destination state code.")
    items: List[TransactionItem] = Field(..., description="Line items on the order.")
    shipping: float = Field(..., description="Total shipping.")
    handling: float = Field(..., description="Total handling.")
    discount: float = Field(..., description="Total discounts (shown as a negative summary line).")
    order_subtotal: float = Field(..., description="items − discount + shipping + handling.")
    sales_tax: float = Field(..., description="Sales tax collected.")
    order_total: float = Field(..., description="order_subtotal + sales_tax.")


class ExemptionUpdateItem(BaseModel):
    csv_import_id: int
    transaction_id: str


class ExemptionUpdateRequest(BaseModel):
    updates: List[ExemptionUpdateItem] = Field(..., min_length=1)
    exemption_type: str


class ExemptionUpdateResponse(BaseModel):
    updated: int


def _completed_imports(db: Session, csv_import_id: Optional[int]) -> list[tuple[int, str]]:
    """(id, filename) for the completed imports in scope."""
    if csv_import_id is not None:
        record = db.get(CsvImport, csv_import_id)
        if record is None:
            raise HTTPException(status_code=404, detail="CSV import not found")
        if record.status != CsvImportStatus.completed:
            return []
        return [(record.id, record.filename)]
    rows = db.query(CsvImport).filter(CsvImport.status == CsvImportStatus.completed).all()
    return [(r.id, r.filename) for r in rows]


def _parse_date(value: str, field: str) -> date:
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise HTTPException(
        status_code=400, detail=f"Invalid {field} date '{value}'. Use YYYY-MM-DD or MM/DD/YYYY."
    )


@router.get("", response_model=TransactionListResponse, summary="List imported transactions")
@router.get("/", response_model=TransactionListResponse, include_in_schema=False)
def list_transactions(
    csv_import_id: Optional[int] = Query(
        None, description="Only transactions imported from this spreadsheet."
    ),
    provider_tranx_id: Optional[str] = Query(None, description="Exact (case-insensitive) match on the full transaction id."),
    state: Optional[str] = Query(None, description="Filter by ship-to state code."),
    provider: Optional[str] = Query(None, description="Filter by source provider."),
    tax_collection: Optional[str] = Query(
        None, description="'taxed' (tax > 0), 'non-taxed' (tax == 0), or 'all'."
    ),
    start: Optional[str] = Query(None, description="Only transactions on/after this date."),
    end: Optional[str] = Query(None, description="Only transactions on/before this date."),
    variance: Optional[str] = Query(
        None,
        description="'over' (tax_collected > tax_expected) or 'under' (< expected). "
        "Backs the Transaction-Insights drill-down.",
    ),
    limit: int = Query(500, ge=1, le=2000, description="Max transactions to return."),
    offset: int = Query(0, ge=0, description="Number of transactions to skip."),
    db: Session = DbSession,
) -> TransactionListResponse:
    imports = _completed_imports(db, csv_import_id)

    records: list[dict] = []
    for import_id, filename in imports:
        source = resolve_source(filename)
        if source is None or not source.exists():
            # A completed import must have its source file; surface the
            # inconsistency instead of returning silently-incomplete totals.
            raise HTTPException(
                status_code=500,
                detail=f"Source file for a completed import is missing: {filename}",
            )
        for record in transactions_from_csv(source):
            records.append({**record, "csv_import_id": import_id})

    # Apply persisted exemption overrides (edits made from "Mark exempt").
    import_ids = [import_id for import_id, _ in imports]
    if import_ids:
        overrides = {
            (o.csv_import_id, o.transaction_external_id): o.exemption_type
            for o in db.query(TransactionExemptionOverride)
            .filter(TransactionExemptionOverride.csv_import_id.in_(import_ids))
            .all()
        }
        if overrides:
            for record in records:
                key = (record["csv_import_id"], record["id"])
                if key in overrides:
                    record["exemption_type"] = overrides[key]

    # Apply filters.
    if provider_tranx_id:
        # Exact (case-insensitive) match on the full transaction id — a partial
        # / numeric-only fragment must not match.
        needle = provider_tranx_id.strip().lower()
        records = [r for r in records if r["id"].lower() == needle]
    if state:
        records = [r for r in records if r["ship_to_state"] == state]
    if provider:
        records = [r for r in records if r["provider"] == provider]
    if tax_collection == "taxed":
        records = [r for r in records if r["tax_collected"] != 0]
    elif tax_collection == "non-taxed":
        records = [r for r in records if r["tax_collected"] == 0]
    if start:
        start_date = _parse_date(start, "start")
        records = [r for r in records if date.fromisoformat(r["date"][:10]) >= start_date]
    if end:
        end_date = _parse_date(end, "end")
        records = [r for r in records if date.fromisoformat(r["date"][:10]) <= end_date]

    # Expected tax per transaction, then the Transaction-Insights variance filter:
    # 'over' = collected more than expected, 'under' = collected less.
    for r in records:
        r["tax_expected"] = _expected_tax(r)
    if variance == "over":
        records = [r for r in records if r["tax_collected"] > r["tax_expected"]]
    elif variance == "under":
        records = [r for r in records if r["tax_collected"] < r["tax_expected"]]

    # Newest first (dates are ISO strings, so lexical sort is chronological).
    records.sort(key=lambda t: t["date"], reverse=True)

    total = len(records)
    page = records[offset : offset + limit]
    return TransactionListResponse(
        transactions=[TransactionEntry.model_validate(r) for r in page],
        total=total,
    )


@router.get(
    "/{transaction_id}",
    response_model=TransactionDetail,
    summary="Transaction detail (line items + money breakdown)",
)
def get_transaction(
    transaction_id: str,
    csv_import_id: int = Query(..., description="Import the transaction belongs to."),
    db: Session = DbSession,
) -> TransactionDetail:
    """Full detail for one transaction — backs the Transaction Details drawer."""
    record = db.get(CsvImport, csv_import_id)
    if record is None or record.status != CsvImportStatus.completed:
        raise HTTPException(status_code=404, detail="Transaction not found")
    source = resolve_source(record.filename)
    if source is None or not source.exists():
        raise HTTPException(status_code=404, detail="Transaction not found")

    detail = transaction_detail_from_csv(source, transaction_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return TransactionDetail.model_validate(detail)


@router.patch("/exemption", response_model=ExemptionUpdateResponse, summary="Update exemption type")
def update_exemption(payload: ExemptionUpdateRequest, db: Session = DbSession) -> ExemptionUpdateResponse:
    """Persist an exemption change for the given transactions (upsert overrides).

    Marketplace and blank exemptions are not valid targets — only the values
    offered by the "Mark exempt" menu are accepted.
    """
    if payload.exemption_type not in _MARK_EXEMPT_VALUES:
        raise HTTPException(status_code=400, detail="Invalid exemption_type")

    # Build the set of editable (csv_import_id, transaction_id) targets from the
    # referenced completed imports, applying any existing overrides. Reject
    # unknown import pairs and non-editable (marketplace / blank) rows before
    # writing anything.
    eligible: set[tuple[int, str]] = set()
    for import_id in {item.csv_import_id for item in payload.updates}:
        record = db.get(CsvImport, import_id)
        if record is None or record.status != CsvImportStatus.completed:
            raise HTTPException(status_code=400, detail=f"Unknown or non-completed import: {import_id}")
        source = resolve_source(record.filename)
        if source is None or not source.exists():
            raise HTTPException(status_code=400, detail=f"Source file unavailable for import: {import_id}")
        existing_overrides = {
            o.transaction_external_id: o.exemption_type
            for o in db.query(TransactionExemptionOverride)
            .filter(TransactionExemptionOverride.csv_import_id == import_id)
            .all()
        }
        for txn in transactions_from_csv(source):
            effective = existing_overrides.get(txn["id"], txn["exemption_type"])
            if _row_editable(effective, txn["tax_collected"]):
                eligible.add((import_id, txn["id"]))

    invalid = [
        (item.csv_import_id, item.transaction_id)
        for item in payload.updates
        if (item.csv_import_id, item.transaction_id) not in eligible
    ]
    if invalid:
        raise HTTPException(
            status_code=400,
            detail=f"Transactions not found or not editable: {invalid}",
        )

    # Atomic upsert (INSERT .. ON CONFLICT DO UPDATE) so concurrent PATCHes for
    # the same target can't race on the unique constraint and abort the batch.
    now = datetime.utcnow()
    try:
        for item in payload.updates:
            stmt = (
                sqlite_insert(TransactionExemptionOverride)
                .values(
                    csv_import_id=item.csv_import_id,
                    transaction_external_id=item.transaction_id,
                    exemption_type=payload.exemption_type,
                    created_at=now,
                    updated_at=now,
                )
                .on_conflict_do_update(
                    index_elements=["csv_import_id", "transaction_external_id"],
                    set_={"exemption_type": payload.exemption_type, "updated_at": now},
                )
            )
            db.execute(stmt)
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to persist exemption changes") from None

    return ExemptionUpdateResponse(updated=len(payload.updates))
