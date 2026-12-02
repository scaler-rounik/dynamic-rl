"""Recurring transactions API routes."""

import calendar
import re
import json
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.customer import Customer
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction, TransactionLine
from app.models.vendor import Vendor
from app.schemas.recurring_transaction import (
    RecurringTransactionCreate,
    RecurringTransactionList,
    RecurringTransactionResponse,
    ReminderBatchFailure,
    ReminderBatchRequest,
    ReminderBatchResponse,
    ReminderCreateTransactionResponse,
    ReminderList,
    ReminderResponse,
)
from app.services.register_sync import sync_register_on_create

router = APIRouter(prefix="/recurring-transactions", tags=["recurring-transactions"])

DEFAULT_COMPANY_ID = 1

#: Template type that surfaces on the Reminders List.
REMINDER_TYPE = "Reminder"

#: Transaction types that carry an open balance when posted from a template.
_BALANCE_TXN_TYPES = {"Bill", "Invoice"}

#: Transaction types whose counterparty is a vendor rather than a customer.
_VENDOR_TXN_TYPES = {
    "Bill",
    "Check",
    "Expense",
    "Purchase Order",
    "Vendor Credit",
    "Credit Card Credit",
    "Non-Posting Charge",
    "Non-Posting Credit",
}


@router.get("", response_model=RecurringTransactionList)
def list_recurring_transactions(db: Session = DbSession) -> RecurringTransactionList:
    """List all recurring transaction templates."""
    items = (
        db.query(RecurringTransaction)
        .filter(RecurringTransaction.company_id == DEFAULT_COMPANY_ID)
        .order_by(RecurringTransaction.template_name.asc())
        .all()
    )
    return RecurringTransactionList(
        recurring_transactions=[
            RecurringTransactionResponse.model_validate(i) for i in items
        ],
        total=len(items),
    )


@router.post("", response_model=RecurringTransactionResponse, status_code=201)
def create_recurring_transaction(
    body: RecurringTransactionCreate, db: Session = DbSession
) -> RecurringTransactionResponse:
    """Create a new recurring transaction template."""
    if body.lines_json is not None:
        try:
            json.loads(body.lines_json)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="Invalid lines_json format")

    rt = RecurringTransaction(
        company_id=DEFAULT_COMPANY_ID,
        template_name=body.template_name.strip(),
        type=body.type,
        txn_type=body.txn_type,
        interval=body.interval,
        previous_date=body.previous_date,
        next_date=body.next_date,
        customer_vendor=body.customer_vendor,
        amount=body.amount,
        customer_vendor_id=body.customer_vendor_id,
        terms=body.terms,
        memo=body.memo,
        mailing_address=body.mailing_address,
        category=body.category,
        description=body.description,
        doc_number=body.doc_number,
        due_date=body.due_date,
        bank_account=body.bank_account,
        lines_json=body.lines_json,
    )
    db.add(rt)
    db.commit()
    db.refresh(rt)
    return RecurringTransactionResponse.model_validate(rt)


def _parse_date(date_str: str | None) -> datetime | None:
    """Parse a stored MM/DD/YYYY template date, tolerating blanks and 'Paused'."""
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str, "%m/%d/%Y")
    except ValueError:
        return None


def _to_iso_date(date_str: str) -> str:
    """Convert a template date (MM/DD/YYYY) to the transaction format (YYYY-MM-DD)."""
    parsed = _parse_date(date_str)
    if not parsed:
        raise HTTPException(status_code=400, detail=f"Invalid date '{date_str}'")
    return parsed.strftime("%Y-%m-%d")


def _reminder_rows(
    db: Session, name: str | None, txn_type: str | None
) -> list[RecurringTransaction]:
    """Reminder templates for the company, sorted by transaction date ascending."""
    query = db.query(RecurringTransaction).filter(
        RecurringTransaction.company_id == DEFAULT_COMPANY_ID,
        RecurringTransaction.type == REMINDER_TYPE,
    )
    if name and name.strip():
        query = query.filter(RecurringTransaction.template_name.ilike(f"%{name.strip()}%"))
    if txn_type and txn_type != "All":
        query = query.filter(RecurringTransaction.txn_type == txn_type)

    # next_date is a MM/DD/YYYY string, so ordering has to happen on parsed dates.
    # Undated (paused / unscheduled) templates sort last.
    return sorted(
        query.all(),
        key=lambda r: (_parse_date(r.next_date) or datetime.max, r.template_name.lower()),
    )


def _to_reminder(rt: RecurringTransaction) -> ReminderResponse:
    return ReminderResponse(
        id=rt.id,
        template_name=rt.template_name,
        txn_type=rt.txn_type,
        interval=rt.interval,
        txn_date=rt.next_date,
        amount=rt.amount,
        customer_vendor=rt.customer_vendor,
    )


def _lines_from_template(rt: RecurringTransaction) -> list[TransactionLine]:
    """Rebuild transaction lines from the template's stored lines_json."""
    if not rt.lines_json:
        return []
    try:
        parsed = json.loads(rt.lines_json)
    except json.JSONDecodeError:
        return []

    lines: list[TransactionLine] = []
    for line in parsed.get("categoryLines") or []:
        lines.append(
            TransactionLine(
                line_number=len(lines) + 1,
                category=line.get("category") or None,
                description=line.get("description") or None,
                amount=float(line.get("amount") or 0),
                billable=bool(line.get("billable")),
                tax=bool(line.get("tax")),
                customer_name=line.get("customer") or None,
            )
        )
    for line in parsed.get("itemLines") or []:
        lines.append(
            TransactionLine(
                line_number=len(lines) + 1,
                category=line.get("productService") or None,
                description=line.get("description") or None,
                amount=float(line.get("amount") or 0),
                quantity=float(line["qty"]) if line.get("qty") else None,
                unit_price=float(line["rate"]) if line.get("rate") else None,
                billable=bool(line.get("billable")),
                tax=bool(line.get("tax")),
                customer_name=line.get("customer") or None,
            )
        )
    return lines


def _post_transaction_from_template(
    db: Session, rt: RecurringTransaction
) -> Transaction:
    """Post a real transaction from a reminder template and advance its schedule."""
    if not rt.next_date or rt.next_date == "Paused":
        raise HTTPException(
            status_code=400,
            detail="Cannot create: template is paused or has no transaction date",
        )

    txn_date = _to_iso_date(rt.next_date)
    parsed_due = _parse_date(rt.due_date)
    due_date = parsed_due.strftime("%Y-%m-%d") if parsed_due else txn_date
    has_balance = rt.txn_type in _BALANCE_TXN_TYPES

    txn = Transaction(
        company_id=DEFAULT_COMPANY_ID,
        txn_type=rt.txn_type,
        txn_date=txn_date,
        due_date=due_date,
        payee_name=rt.customer_vendor,
        subtotal=rt.amount,
        tax_amount=0.0,
        total=rt.amount,
        balance_due=rt.amount if has_balance else 0.0,
        status="Open" if has_balance else None,
        memo=rt.memo,
        txn_number=rt.doc_number,
    )

    if rt.customer_vendor:
        if rt.txn_type in _VENDOR_TXN_TYPES:
            vendor = (
                db.query(Vendor)
                .filter(
                    Vendor.company_id == DEFAULT_COMPANY_ID,
                    Vendor.display_name == rt.customer_vendor,
                )
                .first()
            )
            if vendor:
                txn.vendor_id = vendor.id
        else:
            customer = (
                db.query(Customer)
                .filter(
                    Customer.company_id == DEFAULT_COMPANY_ID,
                    Customer.display_name == rt.customer_vendor,
                )
                .first()
            )
            if customer:
                txn.customer_id = customer.id

    db.add(txn)
    db.flush()

    lines = _lines_from_template(rt)
    for line in lines:
        line.transaction_id = txn.id
        db.add(line)

    categories = {line.category for line in lines if line.category}
    if len(categories) > 1:
        txn.category = "--Split--"
    elif len(categories) == 1:
        txn.category = next(iter(categories))
    elif rt.category:
        txn.category = rt.category

    db.flush()
    sync_register_on_create(db, txn)

    # Posting a reminder consumes the occurrence: roll the schedule forward.
    rt.previous_date = rt.next_date
    try:
        rt.next_date = _advance_date(rt.next_date, rt.interval)
    except ValueError:
        rt.next_date = None

    return txn


# NOTE: /reminders must stay above the /{rt_id} routes — FastAPI matches in
# declaration order and would otherwise parse "reminders" as an int path param.
@router.get("/reminders", response_model=ReminderList)
def list_reminders(
    name: str | None = Query(default=None),
    txn_type: str | None = Query(default=None),
    db: Session = DbSession,
) -> ReminderList:
    """List recurring reminder templates for the Reminders List page."""
    rows = _reminder_rows(db, name, txn_type)
    return ReminderList(
        reminders=[_to_reminder(r) for r in rows],
        total=len(rows),
    )


@router.post("/reminders/batch", response_model=ReminderBatchResponse)
def batch_reminder_action(
    body: ReminderBatchRequest, db: Session = DbSession
) -> ReminderBatchResponse:
    """Run the Create or Skip batch action over the selected reminder templates."""
    processed: list[int] = []
    failed: list[ReminderBatchFailure] = []
    created_transaction_ids: list[int] = []

    for rt_id in body.ids:
        rt = (
            db.query(RecurringTransaction)
            .filter(
                RecurringTransaction.id == rt_id,
                RecurringTransaction.company_id == DEFAULT_COMPANY_ID,
                RecurringTransaction.type == REMINDER_TYPE,
            )
            .first()
        )
        if not rt:
            failed.append(ReminderBatchFailure(id=rt_id, detail="Reminder not found"))
            continue

        try:
            if body.action == "create":
                txn = _post_transaction_from_template(db, rt)
                created_transaction_ids.append(txn.id)
            else:
                if not rt.next_date or rt.next_date == "Paused":
                    raise HTTPException(
                        status_code=400,
                        detail="Cannot skip: template is paused or has no transaction date",
                    )
                advanced = _advance_date(rt.next_date, rt.interval)
                rt.previous_date = rt.next_date
                rt.next_date = advanced
            processed.append(rt_id)
        except (HTTPException, ValueError) as err:
            detail = err.detail if isinstance(err, HTTPException) else str(err)
            failed.append(ReminderBatchFailure(id=rt_id, detail=str(detail)))

    db.commit()
    return ReminderBatchResponse(
        success=not failed,
        action=body.action,
        processed=processed,
        failed=failed,
        created_transaction_ids=created_transaction_ids,
    )


@router.get("/{rt_id}", response_model=RecurringTransactionResponse)
def get_recurring_transaction(
    rt_id: int, db: Session = DbSession
) -> RecurringTransactionResponse:
    """Get a single recurring transaction by ID."""
    rt = (
        db.query(RecurringTransaction)
        .filter(
            RecurringTransaction.id == rt_id,
            RecurringTransaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not rt:
        raise HTTPException(status_code=404, detail="Recurring transaction not found")
    return RecurringTransactionResponse.model_validate(rt)


@router.put("/{rt_id}", response_model=RecurringTransactionResponse)
def update_recurring_transaction(
    rt_id: int, body: RecurringTransactionCreate, db: Session = DbSession
) -> RecurringTransactionResponse:
    """Update a recurring transaction template."""
    rt = (
        db.query(RecurringTransaction)
        .filter(
            RecurringTransaction.id == rt_id,
            RecurringTransaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not rt:
        raise HTTPException(status_code=404, detail="Recurring transaction not found")

    if body.lines_json is not None:
        try:
            json.loads(body.lines_json)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="Invalid lines_json format")

    rt.template_name = body.template_name.strip()
    rt.type = body.type
    rt.txn_type = body.txn_type
    rt.interval = body.interval
    rt.previous_date = body.previous_date
    rt.next_date = body.next_date
    rt.customer_vendor = body.customer_vendor
    rt.amount = body.amount
    rt.customer_vendor_id = body.customer_vendor_id
    rt.terms = body.terms
    rt.memo = body.memo
    rt.mailing_address = body.mailing_address
    rt.category = body.category
    rt.description = body.description
    rt.doc_number = body.doc_number
    rt.due_date = body.due_date
    rt.bank_account = body.bank_account
    rt.lines_json = body.lines_json

    db.commit()
    db.refresh(rt)
    return RecurringTransactionResponse.model_validate(rt)


@router.delete("/{rt_id}")
def delete_recurring_transaction(
    rt_id: int, db: Session = DbSession
) -> dict[str, object]:
    """Delete a recurring transaction template."""
    rt = (
        db.query(RecurringTransaction)
        .filter(
            RecurringTransaction.id == rt_id,
            RecurringTransaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not rt:
        raise HTTPException(status_code=404, detail="Recurring transaction not found")
    db.delete(rt)
    db.commit()
    return {"success": True, "id": rt_id}


@router.post("/{rt_id}/pause", response_model=RecurringTransactionResponse)
def pause_recurring_transaction(
    rt_id: int, db: Session = DbSession
) -> RecurringTransactionResponse:
    """Pause a recurring transaction."""
    rt = (
        db.query(RecurringTransaction)
        .filter(
            RecurringTransaction.id == rt_id,
            RecurringTransaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not rt:
        raise HTTPException(status_code=404, detail="Recurring transaction not found")

    if rt.next_date and rt.next_date != "Paused":
        rt.previous_date = rt.next_date
    rt.next_date = "Paused"
    db.commit()
    db.refresh(rt)
    return RecurringTransactionResponse.model_validate(rt)


@router.post("/{rt_id}/resume", response_model=RecurringTransactionResponse)
def resume_recurring_transaction(
    rt_id: int, db: Session = DbSession
) -> RecurringTransactionResponse:
    """Resume a paused recurring transaction."""
    rt = (
        db.query(RecurringTransaction)
        .filter(
            RecurringTransaction.id == rt_id,
            RecurringTransaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not rt:
        raise HTTPException(status_code=404, detail="Recurring transaction not found")

    if rt.next_date == "Paused":
        if not rt.previous_date:
            raise HTTPException(
                status_code=400,
                detail="Cannot resume recurring transaction: previous_date missing",
            )
        rt.next_date = rt.previous_date
        rt.previous_date = None
    db.commit()
    db.refresh(rt)
    return RecurringTransactionResponse.model_validate(rt)


def _advance_date(date_str: str, interval: str) -> str:
    """Advance a date string (MM/DD/YYYY) by one interval period.

    Intervals may carry a multiplier ("Every 2 Months"), so the count is read
    off the string rather than assumed to be 1.
    """
    dt = datetime.strptime(date_str, "%m/%d/%Y")

    lower = interval.lower()
    count_match = re.search(r"\d+", lower)
    count = max(int(count_match.group()) if count_match else 1, 1)

    if "month" in lower:
        total = (dt.year * 12 + dt.month - 1) + count
        year, month = divmod(total, 12)
        month += 1
        last_day = calendar.monthrange(year, month)[1]
        dt = dt.replace(year=year, month=month, day=min(dt.day, last_day))
    elif "week" in lower:
        dt += timedelta(weeks=count)
    elif "day" in lower:
        dt += timedelta(days=count)
    elif "year" in lower:
        target_year = dt.year + count
        last_day = calendar.monthrange(target_year, dt.month)[1]
        dt = dt.replace(year=target_year, day=min(dt.day, last_day))
    else:
        raise ValueError(f"Unsupported interval '{interval}' for date '{date_str}'")

    return dt.strftime("%m/%d/%Y")


@router.post("/{rt_id}/skip", response_model=RecurringTransactionResponse)
def skip_next_date(
    rt_id: int, db: Session = DbSession
) -> RecurringTransactionResponse:
    """Skip the next date by advancing it one interval."""
    rt = (
        db.query(RecurringTransaction)
        .filter(
            RecurringTransaction.id == rt_id,
            RecurringTransaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not rt:
        raise HTTPException(status_code=404, detail="Recurring transaction not found")

    if not rt.next_date or rt.next_date == "Paused":
        raise HTTPException(status_code=400, detail="Cannot skip: transaction is paused or has no next_date")

    try:
        advanced = _advance_date(rt.next_date, rt.interval)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=f"Invalid next_date format: {err}") from err
    rt.previous_date = rt.next_date
    rt.next_date = advanced

    db.commit()
    db.refresh(rt)
    return RecurringTransactionResponse.model_validate(rt)


@router.post(
    "/{rt_id}/create-transaction",
    response_model=ReminderCreateTransactionResponse,
    status_code=201,
)
def create_transaction_from_template(
    rt_id: int, db: Session = DbSession
) -> ReminderCreateTransactionResponse:
    """Post the next occurrence of a template as a real transaction."""
    rt = (
        db.query(RecurringTransaction)
        .filter(
            RecurringTransaction.id == rt_id,
            RecurringTransaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not rt:
        raise HTTPException(status_code=404, detail="Recurring transaction not found")

    txn = _post_transaction_from_template(db, rt)
    db.commit()
    db.refresh(rt)
    return ReminderCreateTransactionResponse(
        success=True,
        transaction_id=txn.id,
        recurring_transaction=RecurringTransactionResponse.model_validate(rt),
    )
