"""Transaction API routes."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import Integer, cast, func, or_
from sqlalchemy.orm import Session, joinedload, subqueryload

from app.api.deps import DbSession
from app.models.account import Account
from app.models.company import Company
from app.models.transaction import Transaction, TransactionLine
from app.models.vendor import Vendor
from app.schemas.transaction import (
    TransactionCreate,
    TransactionList,
    TransactionResponse,
    TransactionUpdate,
)
from app.services.register_sync import (
    sync_register_on_create,
    sync_register_on_delete,
    sync_register_on_update,
)
from app.services.transaction_links import link_vendor_and_payable

router = APIRouter(tags=["transactions"])

DEFAULT_COMPANY_ID = 1


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


_EXPENSE_TXN_TYPES = {
    "Expense", "Cash Expense", "Credit Card Expense", "Credit Card Credit", "Check",
    "Credit Card Payment",
}


def _update_account_balance(
    db: Session,
    account_id: int | None,
    amount: float,
    txn_type: str,
    reverse_amount: float = 0.0,
) -> None:
    """Adjust the payment account balance for expense-type transactions.

    For Bank / asset accounts: spending decreases balance (balance -= delta).
    For Credit Card accounts: charging increases the liability (balance += delta),
    EXCEPT for Credit Card Payments where the bank is debited normally.
    """
    if not account_id or txn_type not in _EXPENSE_TXN_TYPES:
        return
    acct = db.query(Account).filter(Account.id == account_id).first()
    if not acct:
        return
    delta = amount - reverse_amount
    if acct.account_type == "Credit Card":
        if txn_type == "Credit Card Credit":
            # A credit/refund reduces the amount owed
            acct.balance -= delta
        else:
            # A charge increases the amount owed
            acct.balance += delta
    else:
        # Bank / asset accounts: spending decreases balance
        acct.balance -= delta


def _update_cc_payment_balance(
    db: Session,
    cc_account_id: int | None,
    amount: float,
    txn_type: str,
    reverse_amount: float = 0.0,
) -> None:
    """For Credit Card Payment: reduce the credit card liability balance.

    Bank account is handled by _update_account_balance via account_id.
    This function handles the credit card side.
    """
    if txn_type != "Credit Card Payment" or not cc_account_id:
        return
    cc_acct = db.query(Account).filter(Account.id == cc_account_id).first()
    if cc_acct:
        cc_acct.balance -= (amount - reverse_amount)


def _account_by_name(db: Session, name: str) -> Account | None:
    """An account of this company, matched on its name or its display name."""
    return (
        db.query(Account)
        .filter(
            Account.company_id == DEFAULT_COMPANY_ID,
            or_(Account.name == name, Account.display_name == name),
        )
        .first()
    )


def _compute_category(txn: Transaction) -> str | None:
    """Derive display category from transaction or its line items.

    Priority:
    1. An explicitly stored txn.category wins.
    2. Otherwise derive from line items: multiple distinct → "--Split--",
       single → that name.
    """
    if txn.category:
        return txn.category
    if txn.lines:
        categories = {line.category for line in txn.lines if line.category}
        if len(categories) > 1:
            return "--Split--"
        if len(categories) == 1:
            return next(iter(categories))
    return None


def _txn_to_response(txn: Transaction) -> TransactionResponse:
    """Convert a Transaction ORM object to a response schema."""
    data = TransactionResponse.model_validate(txn)
    if txn.customer:
        data.customer_name = txn.customer.display_name
    if txn.vendor:
        data.vendor_name = txn.vendor.display_name
    # Derive category from lines if not set at transaction level
    data.category = _compute_category(txn)
    # Populate item_name on each line from the item relationship
    for i, line in enumerate(txn.lines):
        if line.item and line.item_id:
            data.lines[i].item_name = line.item.name
    return data


def _query_transactions(
    db: Session,
    txn_type: str | None = None,
    status: str | None = None,
    vendor_id: int | None = None,
) -> list[Transaction]:
    """Build and execute a transaction query with optional filters."""
    query = (
        db.query(Transaction)
        .options(subqueryload(Transaction.lines).joinedload(TransactionLine.item))
        .options(joinedload(Transaction.customer))
        .options(joinedload(Transaction.vendor))
        .filter(Transaction.company_id == DEFAULT_COMPANY_ID)
    )
    if txn_type is not None:
        query = query.filter(Transaction.txn_type == txn_type)
    if status is not None:
        query = query.filter(func.lower(Transaction.status) == status.lower())
    if vendor_id is not None:
        vendor = db.query(Vendor).filter(Vendor.id == vendor_id).first()
        if vendor:
            query = query.filter(
                or_(Transaction.vendor_id == vendor_id, Transaction.payee_name == vendor.display_name)
            )
        else:
            query = query.filter(Transaction.vendor_id == vendor_id)
    return query.order_by(Transaction.txn_date.desc(), Transaction.id.desc()).all()


@router.get("/transactions/next-number")
def get_next_txn_number(
    txn_type: str = "Sales Order",
    db: Session = DbSession,
) -> dict[str, str]:
    """Return the next available txn_number for a given transaction type."""
    rows = (
        db.query(Transaction.txn_number)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type.ilike(txn_type),
            Transaction.txn_number.isnot(None),
        )
        .all()
    )
    # Default floor depends on transaction type
    default_floors: dict[str, int] = {"sales order": 1000, "invoice": 1000, "estimate": 1000, "item receipt": 1000, "bill payment": 1000}
    max_num = default_floors.get(txn_type.lower(), 0)
    for (num_str,) in rows:
        if num_str and num_str.isdigit():
            val = int(num_str)
            if val > max_num:
                max_num = val
    return {"next_number": str(max_num + 1)}


@router.get("/transactions", response_model=TransactionList)
def list_transactions(
    txn_type: str | None = None,
    status: str | None = None,
    vendor_id: int | None = None,
    db: Session = DbSession,
) -> TransactionList:
    """List all transactions with optional type/status filters."""
    txns = _query_transactions(db, txn_type=txn_type, status=status, vendor_id=vendor_id)
    return TransactionList(
        transactions=[_txn_to_response(t) for t in txns],
        total=len(txns),
    )


@router.get("/transactions/{txn_id}", response_model=TransactionResponse)
def get_transaction(txn_id: int, db: Session = DbSession) -> TransactionResponse:
    """Get a single transaction by ID."""
    txn = (
        db.query(Transaction)
        .options(subqueryload(Transaction.lines).joinedload(TransactionLine.item))
        .options(joinedload(Transaction.customer))
        .options(joinedload(Transaction.vendor))
        .filter(
            Transaction.id == txn_id,
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return _txn_to_response(txn)


@router.post("/transactions", response_model=TransactionResponse, status_code=201)
def create_transaction(
    body: TransactionCreate, db: Session = DbSession
) -> TransactionResponse:
    """Create a new transaction with optional line items."""
    _get_company(db)
    lines_data = body.lines
    txn_data = body.model_dump(exclude={"lines"})
    link_vendor_and_payable(db, txn_data)

    txn = Transaction(company_id=DEFAULT_COMPANY_ID, **txn_data)
    db.add(txn)
    db.flush()

    # Auto-generate txn_number for Charge/Credit/Delayed Charge/Delayed Credit types
    if txn.txn_type in ("Charge", "Credit", "Delayed Charge", "Delayed Credit") and not txn.txn_number:
        # Find the next sequential number for this type
        max_num = (
            db.query(func.max(cast(Transaction.txn_number, Integer)))
            .filter(
                Transaction.company_id == DEFAULT_COMPANY_ID,
                Transaction.txn_type == txn.txn_type,
                Transaction.txn_number.isnot(None),
            )
            .scalar()
        ) or 0
        txn.txn_number = str(max_num + 1)
        db.flush()

    # Auto-set due_date for types that should show it
    if txn.txn_type in ("Charge", "Credit", "Delayed Charge", "Delayed Credit", "Time Charge", "Payment") and not txn.due_date:
        txn.due_date = txn.txn_date

    for line_payload in lines_data:
        line = TransactionLine(transaction_id=txn.id, **line_payload.model_dump())
        db.add(line)

    # Auto-set category from lines: "--Split--" if multiple, single name if one
    line_categories = {lp.category for lp in lines_data if lp.category}
    if len(line_categories) > 1:
        txn.category = "--Split--"
    elif len(line_categories) == 1:
        txn.category = next(iter(line_categories))

    # Update payment account balance for expense-type transactions
    _update_account_balance(db, txn.account_id, txn.total, txn.txn_type)
    # For CC payments, also reduce the credit card liability balance
    cc_acct_id = next((lp.account_id for lp in lines_data if lp.account_id), None)
    _update_cc_payment_balance(db, cc_acct_id, txn.total, txn.txn_type)

    db.flush()
    sync_register_on_create(db, txn)
    db.commit()
    db.refresh(txn)
    return _txn_to_response(txn)


@router.put("/transactions/{txn_id}", response_model=TransactionResponse)
def update_transaction(
    txn_id: int, body: TransactionCreate, db: Session = DbSession
) -> TransactionResponse:
    """Update an existing transaction and replace its line items."""
    txn = (
        db.query(Transaction)
        .options(joinedload(Transaction.lines))
        .options(joinedload(Transaction.customer))
        .options(joinedload(Transaction.vendor))
        .filter(
            Transaction.id == txn_id,
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")

    # Capture old values for balance adjustment
    old_total = txn.total
    old_account_id = txn.account_id
    old_txn_type = txn.txn_type
    old_cc_acct_id = next((l.account_id for l in txn.lines if l.account_id), None)

    txn_data = body.model_dump(exclude={"lines"})
    # The body replaces every field, and forms echo only the payee's name back.
    link_vendor_and_payable(db, txn_data, previous=txn)
    for field, value in txn_data.items():
        setattr(txn, field, value)

    txn.lines.clear()
    db.flush()

    for line_payload in body.lines:
        line = TransactionLine(transaction_id=txn.id, **line_payload.model_dump())
        db.add(line)

    # Auto-set category from lines: "--Split--" if multiple, single name if one
    line_categories = {lp.category for lp in body.lines if lp.category}
    if len(line_categories) > 1:
        txn.category = "--Split--"
    elif len(line_categories) == 1:
        txn.category = next(iter(line_categories))

    db.flush()
    # If account changed, reverse old account and deduct from new
    if old_account_id and old_account_id != txn.account_id:
        _update_account_balance(db, old_account_id, 0, old_txn_type, reverse_amount=old_total)
        _update_account_balance(db, txn.account_id, txn.total, txn.txn_type)
    else:
        _update_account_balance(db, txn.account_id, txn.total, txn.txn_type, reverse_amount=old_total)

    # For CC payments, also update the credit card liability balance
    new_cc_acct_id = next((lp.account_id for lp in body.lines if lp.account_id), None)
    if old_txn_type == "Credit Card Payment" and old_cc_acct_id:
        _update_cc_payment_balance(db, old_cc_acct_id, 0, old_txn_type, reverse_amount=old_total)
    if txn.txn_type == "Credit Card Payment" and new_cc_acct_id:
        _update_cc_payment_balance(db, new_cc_acct_id, txn.total, txn.txn_type)

    sync_register_on_update(db, txn)
    db.commit()
    db.refresh(txn)
    return _txn_to_response(txn)


def unlink_source_references(db: Session, txn_id: int) -> int:
    """Detach every transaction that points at ``txn_id`` through ``source_txn_id``.

    ``source_txn_id`` records "this Payment was raised against that Invoice" / "this
    Invoice was converted from that Estimate". It carries no database constraint, so a
    delete left it DANGLING rather than refusing — and a dangling one is worse than a
    refusal: ``payments._resolve_receivable`` walks that column to decide which
    receivable a payment reversal must credit, so a delete used to leave a live pointer
    into a row that is gone. Detaching first is what the real QuickBooks Online API does:
    the payment survives the deletion of the invoice it paid and is simply no longer
    applied to anything.

    Returns how many rows were detached.
    """
    return (
        db.query(Transaction)
        .filter(
            Transaction.source_txn_id == txn_id,
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .update({Transaction.source_txn_id: None}, synchronize_session=False)
    )


@router.delete("/transactions/{txn_id}")
def delete_transaction(
    txn_id: int, db: Session = DbSession
) -> dict[str, object]:
    """Delete a transaction and its line items."""
    txn = (
        db.query(Transaction)
        .filter(
            Transaction.id == txn_id,
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")
    # Reverse account balance changes
    _update_account_balance(db, txn.account_id, 0, txn.txn_type, reverse_amount=txn.total)
    cc_acct_id = next((l.account_id for l in txn.lines if l.account_id), None)
    _update_cc_payment_balance(db, cc_acct_id, 0, txn.txn_type, reverse_amount=txn.total)
    sync_register_on_delete(db, txn)
    unlink_source_references(db, txn_id)
    db.flush()
    db.delete(txn)
    db.commit()
    return {"success": True, "id": txn_id}



# NOTE: /invoices routes (GET list, PATCH, DELETE) are handled by app/api/invoices.py


@router.get("/expenses", response_model=TransactionList)
def list_expenses(
    status: str | None = None,
    vendor_id: int | None = None,
    db: Session = DbSession,
) -> TransactionList:
    """List expense-type transactions, optionally narrowed to one vendor.

    ``vendor_id`` matches the same way ``GET /transactions`` matches it — on the FK or on
    the ``payee_name`` the vendor is spelled as — so "what did we spend with this vendor"
    answers the same on both routes.
    """
    expense_types = list(_EXPENSE_TXN_TYPES)
    query = (
        db.query(Transaction)
        .options(subqueryload(Transaction.lines).joinedload(TransactionLine.item))
        .options(joinedload(Transaction.customer))
        .options(joinedload(Transaction.vendor))
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type.in_(expense_types),
        )
    )
    if status is not None:
        query = query.filter(func.lower(Transaction.status) == status.lower())
    if vendor_id is not None:
        vendor = db.query(Vendor).filter(Vendor.id == vendor_id).first()
        if vendor:
            query = query.filter(or_(Transaction.vendor_id == vendor_id,
                                     Transaction.payee_name == vendor.display_name))
        else:
            query = query.filter(Transaction.vendor_id == vendor_id)
    txns = query.order_by(Transaction.txn_date.desc(), Transaction.id.desc()).all()
    return TransactionList(
        transactions=[_txn_to_response(t) for t in txns],
        total=len(txns),
    )


@router.get("/bills", response_model=TransactionList)
def list_bills(
    status: str | None = None,
    db: Session = DbSession,
) -> TransactionList:
    """List bill transactions."""
    txns = _query_transactions(db, txn_type="Bill", status=status)
    return TransactionList(
        transactions=[_txn_to_response(t) for t in txns],
        total=len(txns),
    )


@router.get("/sales", response_model=TransactionList)
def list_sales(
    status: str | None = None,
    db: Session = DbSession,
) -> TransactionList:
    """List all sales-side transactions."""
    sales_types = [
        "Invoice",
        "Sales Receipt",
        "Payment",
        "Estimate",
        "Credit Memo",
        "Refund",
        "Time Charge",
        "Charge",
        "Billable Expense Charge",
    ]
    query = (
        db.query(Transaction)
        .options(subqueryload(Transaction.lines).joinedload(TransactionLine.item))
        .options(joinedload(Transaction.customer))
        .options(joinedload(Transaction.vendor))
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type.in_(sales_types),
        )
    )
    if status is not None:
        query = query.filter(func.lower(Transaction.status) == status.lower())
    txns = query.order_by(Transaction.txn_date.desc(), Transaction.id.desc()).all()
    return TransactionList(
        transactions=[_txn_to_response(t) for t in txns],
        total=len(txns),
    )


class BillPaymentItem(BaseModel):
    bill_id: int
    amount: float


class BillPaymentCreate(BaseModel):
    payee_name: str
    vendor_id: int | None = None
    payment_account: str | None = None
    payment_date: str
    ref_no: str | None = None
    memo: str | None = None
    payments: list[BillPaymentItem]


class BillPaymentResponse(BaseModel):
    id: int
    updated_bills: list[int]


@router.post("/bill-payments", response_model=BillPaymentResponse, status_code=201)
def create_bill_payment(
    body: BillPaymentCreate, db: Session = DbSession
) -> BillPaymentResponse:
    """Process a bill payment: create a BillPayment transaction and update bill balances."""
    _get_company(db)

    # A negative amount was accepted and then skipped by the `<= 0` guard below, so the
    # call returned `{"id": ..., "updated_bills": []}` — a bill payment that pays nothing,
    # reported as a success. Money going the other way is a vendor credit or a refund,
    # not a payment, and the real QuickBooks Online API refuses it here too.
    negative = [p for p in body.payments if (p.amount or 0.0) < 0]
    if negative:
        raise HTTPException(
            status_code=400,
            detail=(f"the payment to bill {negative[0].bill_id} must not be negative "
                    f"(got {negative[0].amount:.2f})"),
        )
    total_payment = sum(p.amount for p in body.payments)
    if total_payment <= 0:
        raise HTTPException(
            status_code=400,
            detail="a bill payment must pay something: no positive amount was supplied",
        )

    # The account the money leaves. Declared on the body and, until now, never read:
    # the payment decremented the bill and posted no cash side at all, so the bank
    # balance and A/P never moved and 'pay this bill from Checking' reported a success
    # its own follow-up read contradicted.
    payment_account_id: int | None = None
    if body.payment_account:
        account = _account_by_name(db, body.payment_account)
        if not account:
            raise HTTPException(
                status_code=404,
                detail=f"Payment account '{body.payment_account}' not found",
            )
        payment_account_id = account.id

    # Normalise date from MM/DD/YYYY to YYYY-MM-DD for consistency
    raw_date = body.payment_date
    normalised_date = raw_date
    if raw_date and "/" in raw_date:
        parts = raw_date.split("/")
        if len(parts) == 3:
            normalised_date = f"{parts[2]}-{parts[0].zfill(2)}-{parts[1].zfill(2)}"

    payment_txn = Transaction(
        company_id=DEFAULT_COMPANY_ID,
        txn_type="Bill Payment",
        txn_date=normalised_date,
        txn_number=body.ref_no,
        payee_name=body.payee_name,
        vendor_id=body.vendor_id,
        account_id=payment_account_id,
        total=total_payment,
        balance_due=0.0,
        status="Paid",
        memo=body.memo,
    )
    db.add(payment_txn)
    db.flush()

    updated_bill_ids: list[int] = []

    for item in body.payments:
        if item.amount <= 0:
            continue

        bill = (
            db.query(Transaction)
            .filter(
                Transaction.id == item.bill_id,
                Transaction.company_id == DEFAULT_COMPANY_ID,
                Transaction.txn_type == "Bill",
            )
            .first()
        )
        if not bill:
            raise HTTPException(
                status_code=404, detail=f"Bill {item.bill_id} not found"
            )

        # An amount larger than what is owed used to be swallowed: the bill closed at
        # zero and the excess was neither refused, held as a vendor credit, nor
        # recorded anywhere. Refuse it rather than destroy it.
        if item.amount > round(bill.balance_due, 2) + 0.005:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Payment of {item.amount:.2f} exceeds the {bill.balance_due:.2f} "
                    f"still owed on bill {item.bill_id}"
                ),
            )

        bill.balance_due = max(0.0, bill.balance_due - item.amount)
        if bill.balance_due <= 0:
            bill.status = "Paid"
        else:
            bill.status = "Partial"

        updated_bill_ids.append(bill.id)

    db.flush()
    sync_register_on_create(db, payment_txn)
    db.commit()
    db.refresh(payment_txn)

    return BillPaymentResponse(id=payment_txn.id, updated_bills=updated_bill_ids)


class BillPaymentHistoryItem(BaseModel):
    id: int
    payment_date: str
    amount: float


class BillPaymentHistoryResponse(BaseModel):
    bill_id: int
    total_paid: float
    payment_count: int
    has_external_payment: bool
    payments: list[BillPaymentHistoryItem]


@router.get(
    "/bills/{bill_id}/payments",
    response_model=BillPaymentHistoryResponse,
)
def get_bill_payments(bill_id: int, db: Session = DbSession) -> BillPaymentHistoryResponse:
    """Get payment history for a specific bill."""
    bill = (
        db.query(Transaction)
        .filter(
            Transaction.id == bill_id,
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type == "Bill",
        )
        .first()
    )
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found")

    total_paid = bill.total - bill.balance_due

    # Find Bill Payment transactions for same vendor
    payment_txns = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type == "Bill Payment",
            Transaction.payee_name == bill.payee_name,
        )
        .order_by(Transaction.txn_date.desc())
        .all()
    )

    payments = [
        BillPaymentHistoryItem(
            id=p.id,
            payment_date=p.txn_date,
            amount=p.total,
        )
        for p in payment_txns
    ]

    actual_count = len(payments)
    # Flag when bill is paid but no payment transactions exist (e.g. seeded data)
    has_external_payment = actual_count == 0 and total_paid > 0

    return BillPaymentHistoryResponse(
        bill_id=bill_id,
        total_paid=total_paid,
        payment_count=actual_count,
        has_external_payment=has_external_payment,
        payments=payments,
    )
