"""Estimate API routes — full estimate CRUD with transaction sync."""

import calendar
from datetime import date as date_cls, timedelta

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import Integer, cast, func
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.api.transactions import unlink_source_references
from app.models.estimate import Estimate, EstimateLine
from app.models.transaction import Transaction, TransactionLine
from app.schemas.estimate import (
    EstimateCreate,
    EstimateList,
    EstimateResponse,
    EstimateUpdate,
)

router = APIRouter(prefix="/estimates", tags=["estimates"])

STATUS_FILTER_MAP: dict[str, list[str]] = {
    "Pending, expired": ["Pending", "Expired"],
    "Declined": ["Declined", "Rejected"],
    "Accepted": ["Accepted"],
    "Closed": ["Closed"],
    "Converted": ["Converted"],
}

SORT_FIELD_MAP: dict[str, str] = {
    "date": "estimate_date",
    "number": "estimate_number",
    "customer": "customer_name",
    "amount": "total",
    "status": "status",
    "expirationDate": "expiration_date",
}


def _parse_date_str(date_str: str | None) -> date_cls | None:
    if not date_str:
        return None
    parts = date_str.split("/")
    if len(parts) == 3:
        try:
            return date_cls(int(parts[2]), int(parts[0]), int(parts[1]))
        except (ValueError, TypeError):
            pass
    parts = date_str.split("-")
    if len(parts) == 3:
        try:
            return date_cls(int(parts[0]), int(parts[1]), int(parts[2]))
        except (ValueError, TypeError):
            pass
    return None


def _subtract_months(d: date_cls, n: int) -> date_cls:
    m = d.month - n
    y = d.year
    while m <= 0:
        m += 12
        y -= 1
    max_day = calendar.monthrange(y, m)[1]
    return date_cls(y, m, min(d.day, max_day))


def _get_date_range(option: str) -> tuple[date_cls, date_cls] | None:
    today = date_cls.today()
    if option == "Today":
        return today, today
    if option == "Yesterday":
        d = today - timedelta(days=1)
        return d, d
    if option == "This week":
        # Sunday-based week (matching JS getDay() behaviour)
        weekday = today.isoweekday() % 7  # 0=Sun … 6=Sat
        return today - timedelta(days=weekday), today
    if option == "Last week":
        weekday = today.isoweekday() % 7
        end = today - timedelta(days=weekday + 1)
        return end - timedelta(days=6), end
    if option == "This month":
        return today.replace(day=1), today
    if option == "Last month":
        first_this = today.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        return last_prev.replace(day=1), last_prev
    if option == "Last 30 days":
        return today - timedelta(days=30), today
    if option == "This quarter":
        q = (today.month - 1) // 3
        return date_cls(today.year, q * 3 + 1, 1), today
    if option == "Last quarter":
        q = (today.month - 1) // 3
        if q == 0:
            start = date_cls(today.year - 1, 10, 1)
            end = date_cls(today.year - 1, 12, 31)
        else:
            start = date_cls(today.year, (q - 1) * 3 + 1, 1)
            end = date_cls(today.year, q * 3 + 1, 1) - timedelta(days=1)
        return start, end
    if option == "Last 3 months":
        return _subtract_months(today, 3), today
    if option == "Last 6 months":
        return _subtract_months(today, 6), today
    if option == "Last 12 months":
        return date_cls(today.year - 1, today.month, today.day), today
    if option == "Year to date":
        return date_cls(today.year, 1, 1), today
    if option == "This year":
        return date_cls(today.year, 1, 1), date_cls(today.year, 12, 31)
    if option == "2025":
        return date_cls(2025, 1, 1), date_cls(2025, 12, 31)
    return None


def _sort_key(est: Estimate, field: str) -> date_cls | str | float:
    val = getattr(est, field, None)
    if field in ("estimate_date", "expiration_date"):
        return _parse_date_str(val) or date_cls.min
    if isinstance(val, float):
        return val
    return (val or "").lower()

DEFAULT_COMPANY_ID = 1


def _estimate_to_response(est: Estimate) -> EstimateResponse:
    return EstimateResponse.model_validate(est)


def _to_iso_date(date_str: str | None) -> str | None:
    """Convert MM/DD/YYYY to YYYY-MM-DD for the transactions table."""
    if not date_str:
        return None
    parts = date_str.split("/")
    if len(parts) == 3 and len(parts[2]) == 4:
        return f"{parts[2]}-{parts[0].zfill(2)}-{parts[1].zfill(2)}"
    return date_str  # Already ISO or unknown format


def _sync_transaction(db: Session, est: Estimate) -> Transaction:
    """Create or update the matching transaction record."""
    if est.transaction_id:
        txn = db.query(Transaction).filter(Transaction.id == est.transaction_id).first()
        if txn:
            txn.txn_date = _to_iso_date(est.estimate_date)
            txn.due_date = _to_iso_date(est.expiration_date)
            txn.customer_id = est.customer_id
            txn.txn_number = est.estimate_number
            txn.subtotal = est.subtotal
            txn.tax_amount = est.tax_amount
            txn.total = est.total
            txn.balance_due = est.total
            txn.status = est.status
            txn.memo = est.note_to_customer or est.memo_on_statement
            for old_line in txn.lines:
                db.delete(old_line)
            db.flush()
            for est_line in est.lines:
                if est_line.line_type == "item":
                    db.add(TransactionLine(
                        transaction_id=txn.id,
                        line_number=est_line.line_number,
                        item_id=est_line.item_id,
                        description=est_line.description,
                        quantity=est_line.quantity,
                        unit_price=est_line.unit_price,
                        amount=est_line.amount,
                    ))
            return txn

    txn = Transaction(
        company_id=DEFAULT_COMPANY_ID,
        txn_type="Estimate",
        txn_number=est.estimate_number,
        txn_date=_to_iso_date(est.estimate_date),
        due_date=_to_iso_date(est.expiration_date),
        customer_id=est.customer_id,
        subtotal=est.subtotal,
        tax_amount=est.tax_amount,
        total=est.total,
        balance_due=est.total,
        status=est.status,
        memo=est.note_to_customer or est.memo_on_statement,
    )
    db.add(txn)
    db.flush()

    for est_line in est.lines:
        if est_line.line_type == "item":
            db.add(TransactionLine(
                transaction_id=txn.id,
                line_number=est_line.line_number,
                item_id=est_line.item_id,
                description=est_line.description,
                quantity=est_line.quantity,
                unit_price=est_line.unit_price,
                amount=est_line.amount,
            ))

    return txn


@router.post("", response_model=EstimateResponse, status_code=201)
def create_estimate(
    body: EstimateCreate, db: Session = DbSession
) -> EstimateResponse:
    """Create a new estimate and sync to transactions table."""
    lines_data = body.lines
    est_data = body.model_dump(exclude={"lines"})
    # Extract transaction_id before creating the Estimate ORM object
    linked_txn_id = est_data.pop("transaction_id", None)
    est = Estimate(company_id=DEFAULT_COMPANY_ID, **est_data)
    # Link to existing transaction (for seeded data that only exists in transactions table)
    if linked_txn_id:
        est.transaction_id = linked_txn_id
    db.add(est)
    db.flush()

    if not est.estimate_number:
        max_num = (
            db.query(func.max(cast(Estimate.estimate_number, Integer)))
            .filter(
                Estimate.company_id == DEFAULT_COMPANY_ID,
                Estimate.estimate_number.isnot(None),
                Estimate.estimate_number.op("GLOB")("[0-9]*"),
            )
            .scalar()
        )
        next_num = (max_num or 1000) + 1
        est.estimate_number = str(next_num)
        db.flush()

    for idx, line_payload in enumerate(lines_data):
        line = EstimateLine(
            estimate_id=est.id,
            line_number=idx + 1,
            **line_payload.model_dump(exclude={"line_number"}),
        )
        db.add(line)
    db.flush()

    txn = _sync_transaction(db, est)
    est.transaction_id = txn.id

    db.commit()
    db.refresh(est)
    return _estimate_to_response(est)


@router.get("", response_model=EstimateList)
def list_estimates(
    db: Session = DbSession,
    status_filter: str | None = Query(default=None),
    date_filter: str | None = Query(default=None),
    sort_by: str | None = Query(default=None),
    sort_order: str = Query(default="asc"),
) -> EstimateList:
    """List estimates with optional filtering and sorting."""
    query = db.query(Estimate).filter(Estimate.company_id == DEFAULT_COMPANY_ID)

    # Status filter
    if status_filter and status_filter != "All":
        allowed = STATUS_FILTER_MAP.get(status_filter, [status_filter])
        query = query.filter(Estimate.status.in_(allowed))

    estimates = query.all()

    # Date filter (Python-side — handles mixed date string formats)
    if date_filter:
        date_range = _get_date_range(date_filter)
        if date_range:
            start, end = date_range
            estimates = [
                e for e in estimates
                if (d := _parse_date_str(e.estimate_date)) is not None
                and start <= d <= end
            ]

    # Sorting
    db_field = SORT_FIELD_MAP.get(sort_by or "", "") if sort_by else ""
    if db_field:
        estimates.sort(
            key=lambda e: _sort_key(e, db_field),
            reverse=(sort_order.lower() == "desc"),
        )
    else:
        estimates.sort(key=lambda e: e.created_at, reverse=True)

    return EstimateList(
        estimates=[_estimate_to_response(e) for e in estimates],
        total=len(estimates),
    )


@router.get("/by-transaction/{txn_id}", response_model=EstimateResponse)
def get_estimate_by_transaction(txn_id: int, db: Session = DbSession) -> EstimateResponse:
    """Look up an estimate by its linked transaction ID."""
    est = (
        db.query(Estimate)
        .filter(Estimate.transaction_id == txn_id, Estimate.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not est:
        raise HTTPException(status_code=404, detail="Estimate not found for this transaction")
    return _estimate_to_response(est)


@router.get("/{estimate_id}", response_model=EstimateResponse)
def get_estimate(estimate_id: int, db: Session = DbSession) -> EstimateResponse:
    """Get a single estimate by ID."""
    est = (
        db.query(Estimate)
        .filter(Estimate.id == estimate_id, Estimate.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not est:
        raise HTTPException(status_code=404, detail="Estimate not found")
    return _estimate_to_response(est)


@router.patch("/{estimate_id}", response_model=EstimateResponse)
def update_estimate(
    estimate_id: int, body: EstimateUpdate, db: Session = DbSession
) -> EstimateResponse:
    """Update an estimate and sync to transactions table."""
    est = (
        db.query(Estimate)
        .filter(Estimate.id == estimate_id, Estimate.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not est:
        raise HTTPException(status_code=404, detail="Estimate not found")

    update_data = body.model_dump(exclude_unset=True)
    lines_data = update_data.pop("lines", None)

    for field, value in update_data.items():
        setattr(est, field, value)

    if lines_data is not None:
        for old_line in est.lines:
            db.delete(old_line)
        db.flush()
        for idx, line_payload in enumerate(lines_data):
            line_payload.pop("line_number", None)
            line = EstimateLine(estimate_id=est.id, line_number=idx + 1, **line_payload)
            db.add(line)
        db.flush()

    _sync_transaction(db, est)

    db.commit()
    db.refresh(est)
    return _estimate_to_response(est)


@router.delete("/{estimate_id}", status_code=204)
def delete_estimate(estimate_id: int, db: Session = DbSession) -> None:
    """Delete an estimate and its linked transaction."""
    est = (
        db.query(Estimate)
        .filter(Estimate.id == estimate_id, Estimate.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not est:
        raise HTTPException(status_code=404, detail="Estimate not found")

    if est.transaction_id:
        txn = db.query(Transaction).filter(Transaction.id == est.transaction_id).first()
        if txn:
            # Break the two links to this mirror row before deleting it. The document's
            # own `transaction_id` is a real FOREIGN KEY and nothing told SQLAlchemy the
            # document depends on its mirror, so the pair was flushed in table order and
            # the parent went first — every seeded invoice (28/28) and sales receipt
            # (4/4) was undeletable, while a freshly created one happened to flush the
            # other way round, which is why no gate ever saw it. `source_txn_id` carries
            # no constraint and so was left DANGLING instead.
            est.transaction_id = None
            unlink_source_references(db, txn.id)
            db.flush()
            db.delete(txn)

    db.delete(est)
    db.commit()
