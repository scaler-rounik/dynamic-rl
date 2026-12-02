"""Invoice API routes — full invoice CRUD with transaction sync."""

from datetime import timedelta

from fastapi import APIRouter, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.api.transactions import unlink_source_references
from app.clock import today as clock_today
from app.models.account import Account
from app.models.credit_memo import CreditMemo
from app.models.customer import Customer
from app.models.invoice import Invoice, InvoiceAttachment, InvoiceLine
from app.models.transaction import Transaction, TransactionLine
from app.schemas.invoice import (
    FindInvoiceResponse,
    InvoiceCreate,
    InvoiceList,
    InvoiceResponse,
    InvoicesMoneyBarSummary,
    InvoiceUpdate,
    NextInvoiceNumberResponse,
)
from app.services.invoice_status import is_overdue
from app.services.register_sync import (
    sync_register_on_create,
    sync_register_on_delete,
    sync_register_on_update,
)

router = APIRouter(prefix="/invoices", tags=["invoices"])

DEFAULT_COMPANY_ID = 1
_MAX_INVOICE_NUMBER_RETRIES = 5


def _compute_next_invoice_number(db: Session) -> str:
    """Compute the next invoice number from both invoices and transactions tables."""
    inv_nums = (
        db.query(Invoice.invoice_number)
        .filter(Invoice.company_id == DEFAULT_COMPANY_ID, Invoice.invoice_number.isnot(None))
        .all()
    )
    txn_nums = (
        db.query(Transaction.txn_number)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type == "Invoice",
            Transaction.txn_number.isnot(None),
        )
        .all()
    )
    all_nums = {r[0] for r in inv_nums if r[0]} | {r[0] for r in txn_nums if r[0]}
    numeric = [int(n) for n in all_nums if n.isdigit()]
    return str(max(numeric, default=1000) + 1)


def _invoice_to_response(inv: Invoice) -> InvoiceResponse:
    return InvoiceResponse.model_validate(inv)


def _sync_transaction(db: Session, inv: Invoice) -> Transaction:
    """Create or update the matching transaction record."""
    if inv.transaction_id:
        txn = db.query(Transaction).filter(Transaction.id == inv.transaction_id).first()
        if txn:
            txn.txn_date = inv.invoice_date
            txn.due_date = inv.due_date
            txn.customer_id = inv.customer_id
            txn.txn_number = inv.invoice_number
            txn.subtotal = inv.subtotal
            txn.tax_amount = inv.tax_amount
            txn.total = inv.total
            txn.balance_due = inv.balance_due
            txn.status = inv.status
            txn.memo = inv.memo_on_statement or inv.note_to_customer
            # Replace lines
            for old_line in txn.lines:
                db.delete(old_line)
            db.flush()
            for inv_line in inv.lines:
                if inv_line.line_type == "item":
                    db.add(TransactionLine(
                        transaction_id=txn.id,
                        line_number=inv_line.line_number,
                        item_id=inv_line.item_id,
                        description=inv_line.description,
                        quantity=inv_line.quantity,
                        unit_price=inv_line.unit_price,
                        amount=inv_line.amount,
                    ))
            return txn

    # Auto-assign Accounts Receivable account for register sync
    ar_account = (
        db.query(Account)
        .filter(
            Account.company_id == DEFAULT_COMPANY_ID,
            Account.account_type == "Accounts receivable (A/R)",
        )
        .first()
    )

    # Create new transaction
    txn = Transaction(
        company_id=DEFAULT_COMPANY_ID,
        txn_type="Invoice",
        txn_number=inv.invoice_number,
        txn_date=inv.invoice_date,
        due_date=inv.due_date,
        customer_id=inv.customer_id,
        account_id=ar_account.id if ar_account else None,
        subtotal=inv.subtotal,
        tax_amount=inv.tax_amount,
        total=inv.total,
        balance_due=inv.balance_due,
        status=inv.status,
        memo=inv.memo_on_statement or inv.note_to_customer,
    )
    db.add(txn)
    db.flush()

    # Link the invoice back to the newly created transaction
    inv.transaction_id = txn.id
    db.flush()

    for inv_line in inv.lines:
        if inv_line.line_type == "item":
            db.add(TransactionLine(
                transaction_id=txn.id,
                line_number=inv_line.line_number,
                item_id=inv_line.item_id,
                description=inv_line.description,
                quantity=inv_line.quantity,
                unit_price=inv_line.unit_price,
                amount=inv_line.amount,
            ))

    return txn


@router.get("/summary", response_model=InvoicesMoneyBarSummary)
def get_invoices_summary(db: Session = DbSession) -> InvoicesMoneyBarSummary:
    """Return summary data for the invoices money bar."""
    today = clock_today()
    year_ago = today - timedelta(days=365)
    thirty_days_ago = today - timedelta(days=30)
    year_ago_str = year_ago.strftime("%Y-%m-%d")
    thirty_days_str = thirty_days_ago.strftime("%Y-%m-%d")

    base = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type == "Invoice",
        )
    )

    # Unpaid — last 365 days
    unpaid = base.filter(
        Transaction.txn_date >= year_ago_str,
        ~Transaction.status.in_(["Paid", "Deposited", "Closed", "Voided"]),
    ).all()

    overdue_amount = 0.0
    not_due_amount = 0.0
    for t in unpaid:
        bal = t.balance_due if t.balance_due is not None else t.total
        if is_overdue(t, today):
            overdue_amount += bal
        else:
            not_due_amount += bal

    # Paid — last 30 days
    paid_txns = base.filter(
        Transaction.txn_date >= thirty_days_str,
        Transaction.status.in_(["Paid", "Deposited"]),
    ).all()

    not_deposited_amount = 0.0
    deposited_amount = 0.0
    for t in paid_txns:
        if t.status == "Deposited":
            deposited_amount += t.total
        else:
            not_deposited_amount += t.total

    return InvoicesMoneyBarSummary(
        unpaid_total=overdue_amount + not_due_amount,
        overdue_amount=overdue_amount,
        not_due_amount=not_due_amount,
        paid_total=not_deposited_amount + deposited_amount,
        not_deposited_amount=not_deposited_amount,
        deposited_amount=deposited_amount,
    )


@router.get("/next-number", response_model=NextInvoiceNumberResponse)
def get_next_invoice_number(db: Session = DbSession) -> NextInvoiceNumberResponse:
    """Return the next available invoice number."""
    return NextInvoiceNumberResponse(next_number=_compute_next_invoice_number(db))


@router.post("", response_model=InvoiceResponse, status_code=201)
def create_invoice(
    body: InvoiceCreate, db: Session = DbSession
) -> InvoiceResponse:
    """Create a new invoice and sync to transactions table.

    Uses a retry loop to handle concurrent invoice-number collisions:
    the DB unique constraint on (company_id, invoice_number) is the
    source of truth; if a commit fails with IntegrityError we rollback,
    recompute the next number, and retry.
    """
    lines_data = body.lines
    source_txn_ids = body.source_txn_ids
    inv_data = body.model_dump(exclude={"lines", "source_txn_ids", "attachments"})

    for attempt in range(_MAX_INVOICE_NUMBER_RETRIES):
        inv = Invoice(company_id=DEFAULT_COMPANY_ID, **inv_data)
        db.add(inv)
        db.flush()

        # Assign or fix invoice number
        if not inv.invoice_number:
            inv.invoice_number = _compute_next_invoice_number(db)
            db.flush()

        for line_payload in lines_data:
            line = InvoiceLine(invoice_id=inv.id, **line_payload.model_dump())
            db.add(line)
        db.flush()

        for att_payload in body.attachments:
            db.add(InvoiceAttachment(invoice_id=inv.id, **att_payload.model_dump()))
        db.flush()

        # Sync to transactions table
        txn = _sync_transaction(db, inv)
        inv.transaction_id = txn.id
        db.flush()
        sync_register_on_create(db, txn)

        # Mark source transactions (Estimates / Delayed Charges / Credits) as Converted
        if source_txn_ids:
            convertible_types = {"Estimate", "Charge", "Credit", "Delayed Charge", "Delayed Credit"}
            source_txns = (
                db.query(Transaction)
                .filter(
                    Transaction.id.in_(source_txn_ids),
                    Transaction.company_id == DEFAULT_COMPANY_ID,
                    Transaction.txn_type.in_(convertible_types),
                )
                .all()
            )
            _today = clock_today().isoformat()
            for src in source_txns:
                src.status = "Converted"
                src.source_txn_id = txn.id  # link to the invoice transaction
                src.due_date = _today  # used as "Converted date" in the drawer
            db.flush()

        # Auto-apply available credits to this invoice
        if inv.customer_id and inv.balance_due > 0:
            from app.services.credit_application import apply_credits_to_invoice
            apply_credits_to_invoice(db, inv)
            # Re-sync transaction if balance changed
            _sync_transaction(db, inv)
            db.flush()

        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if attempt == _MAX_INVOICE_NUMBER_RETRIES - 1:
                raise HTTPException(
                    status_code=409,
                    detail="Could not allocate a unique invoice number",
                )
            # Retry with a freshly computed number
            continue

        db.refresh(inv)
        return _invoice_to_response(inv)

    # Unreachable, but satisfies the type checker
    raise HTTPException(status_code=409, detail="Could not allocate a unique invoice number")


@router.get("", response_model=InvoiceList)
def list_invoices(db: Session = DbSession) -> InvoiceList:
    """List all invoices for the current company."""
    invoices = (
        db.query(Invoice)
        .filter(Invoice.company_id == DEFAULT_COMPANY_ID)
        .order_by(Invoice.created_at.desc())
        .all()
    )
    return InvoiceList(
        invoices=[_invoice_to_response(i) for i in invoices],
        total=len(invoices),
    )


@router.get("/outstanding", response_model=list[FindInvoiceResponse])
def get_outstanding_invoices(
    customer_id: int, db: Session = DbSession
) -> list[FindInvoiceResponse]:
    """Return open/overdue invoices for a given customer from both tables."""
    results: list[FindInvoiceResponse] = []
    seen_ids: set[int] = set()

    # 1) Invoices table
    invoices = (
        db.query(Invoice)
        .filter(
            Invoice.company_id == DEFAULT_COMPANY_ID,
            Invoice.customer_id == customer_id,
            Invoice.status.notin_(["Paid", "Deposited", "Closed", "Voided"]),
        )
        .order_by(Invoice.due_date.asc())
        .all()
    )
    for inv in invoices:
        seen_ids.add(inv.id)
        if inv.transaction_id:
            seen_ids.add(inv.transaction_id)
        results.append(FindInvoiceResponse(
            id=inv.id,
            invoice_number=inv.invoice_number,
            customer_id=inv.customer_id,
            customer_name=inv.customer_name,
            invoice_date=inv.invoice_date,
            due_date=inv.due_date,
            total=inv.total,
            balance_due=inv.balance_due,
            status=inv.status,
        ))

    # 2) Transactions table (fallback for invoices not in invoices table)
    txns = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.customer_id == customer_id,
            Transaction.txn_type == "Invoice",
            Transaction.status.notin_(["Paid", "Deposited", "Closed", "Voided"]),
        )
        .order_by(Transaction.due_date.asc())
        .all()
    )
    for txn in txns:
        if txn.id in seen_ids:
            continue
        customer_name: str | None = None
        if txn.customer_id:
            cust = db.query(Customer).filter(Customer.id == txn.customer_id).first()
            if cust:
                customer_name = cust.display_name
        results.append(FindInvoiceResponse(
            id=txn.id,
            invoice_number=txn.txn_number,
            customer_id=txn.customer_id,
            customer_name=customer_name,
            invoice_date=txn.txn_date or "",
            due_date=txn.due_date or "",
            total=txn.total or 0.0,
            balance_due=txn.balance_due or 0.0,
            status=txn.status or "",
        ))

    return results


@router.get("/by-txn/{txn_id}", response_model=FindInvoiceResponse)
def get_invoice_by_txn_id(txn_id: int, db: Session = DbSession) -> FindInvoiceResponse:
    """Find an invoice by its transaction ID."""
    # Try invoices table first (by transaction_id FK)
    inv = (
        db.query(Invoice)
        .filter(Invoice.transaction_id == txn_id, Invoice.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if inv:
        return FindInvoiceResponse(
            id=inv.id,
            invoice_number=inv.invoice_number,
            customer_id=inv.customer_id,
            customer_name=inv.customer_name,
            invoice_date=inv.invoice_date,
            due_date=inv.due_date,
            total=inv.total,
            balance_due=inv.balance_due,
            status=inv.status,
        )

    # Fall back to transactions table
    txn = (
        db.query(Transaction)
        .filter(
            Transaction.id == txn_id,
            Transaction.txn_type == "Invoice",
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail=f"Invoice with txn_id={txn_id} not found")

    customer_name: str | None = None
    if txn.customer_id:
        cust = db.query(Customer).filter(Customer.id == txn.customer_id).first()
        if cust:
            customer_name = cust.display_name

    return FindInvoiceResponse(
        id=txn.id,
        invoice_number=txn.txn_number,
        customer_id=txn.customer_id,
        customer_name=customer_name,
        invoice_date=txn.txn_date or "",
        due_date=txn.due_date or "",
        total=txn.total or 0.0,
        balance_due=txn.balance_due or 0.0,
        status=txn.status or "",
    )


@router.get("/by-transaction/{transaction_id}", response_model=InvoiceResponse)
def get_invoice_by_transaction(
    transaction_id: int, db: Session = DbSession
) -> InvoiceResponse:
    """Get an invoice by its linked transaction_id."""
    inv = (
        db.query(Invoice)
        .filter(
            Invoice.transaction_id == transaction_id,
            Invoice.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return _invoice_to_response(inv)


@router.get("/by-number/{invoice_number}", response_model=FindInvoiceResponse)
def get_invoice_by_number(invoice_number: str, db: Session = DbSession) -> FindInvoiceResponse:
    """Find an invoice by number — searches invoices table then transactions table."""
    # Try the invoices table first
    inv = (
        db.query(Invoice)
        .filter(Invoice.invoice_number == invoice_number, Invoice.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if inv:
        return FindInvoiceResponse(
            id=inv.id,
            invoice_number=inv.invoice_number,
            customer_id=inv.customer_id,
            customer_name=inv.customer_name,
            invoice_date=inv.invoice_date,
            due_date=inv.due_date,
            total=inv.total,
            balance_due=inv.balance_due,
            status=inv.status,
        )

    # Fall back to transactions table (where most invoice data lives)
    txn = (
        db.query(Transaction)
        .filter(
            Transaction.txn_number == invoice_number,
            Transaction.txn_type == "Invoice",
            Transaction.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail=f"Invoice #{invoice_number} not found")

    # Resolve customer name via join
    customer_name: str | None = None
    if txn.customer_id:
        cust = db.query(Customer).filter(Customer.id == txn.customer_id).first()
        if cust:
            customer_name = cust.display_name

    return FindInvoiceResponse(
        id=txn.id,
        invoice_number=txn.txn_number,
        customer_id=txn.customer_id,
        customer_name=customer_name,
        invoice_date=txn.txn_date or "",
        due_date=txn.due_date or "",
        total=txn.total or 0.0,
        balance_due=txn.balance_due or 0.0,
        status=txn.status or "",
    )


@router.get("/{invoice_id}", response_model=InvoiceResponse)
def get_invoice(invoice_id: int, db: Session = DbSession) -> InvoiceResponse:
    """Get a single invoice by ID or transaction_id."""
    inv = (
        db.query(Invoice)
        .filter(Invoice.id == invoice_id, Invoice.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    # Also try by transaction_id (tables pass transaction IDs)
    if not inv:
        inv = (
            db.query(Invoice)
            .filter(Invoice.transaction_id == invoice_id, Invoice.company_id == DEFAULT_COMPANY_ID)
            .first()
        )
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return _invoice_to_response(inv)


_SETTLED_STATUSES = ("Paid", "Deposited", "Closed")


def _settled_amount(inv: Invoice) -> float:
    """Payments and credits applied so far: what the total no longer owes beyond the deposit."""
    return max(round((inv.total or 0.0) - (inv.deposit_amount or 0.0) - (inv.balance_due or 0.0), 2), 0.0)


def _apply_settled_balance(inv: Invoice, settled: float) -> None:
    """Re-derive balance_due from the (possibly edited) total, keeping what was already settled."""
    if inv.status == "Voided":
        return
    inv.balance_due = max(round((inv.total or 0.0) - (inv.deposit_amount or 0.0) - settled, 2), 0.0)
    if settled <= 0:
        return
    if inv.balance_due > 0:
        inv.status = "Partial"
    elif inv.status not in _SETTLED_STATUSES:
        inv.status = "Paid"


@router.patch("/{invoice_id}", response_model=InvoiceResponse)
def update_invoice(
    invoice_id: int, body: InvoiceUpdate, db: Session = DbSession
) -> InvoiceResponse:
    """Update an invoice and sync to transactions table."""
    inv = (
        db.query(Invoice)
        .filter(Invoice.id == invoice_id, Invoice.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")

    update_data = body.model_dump(exclude_unset=True)
    lines_data = update_data.pop("lines", None)
    attachments_data = update_data.pop("attachments", None)
    # The balance is server-owned: the form re-derives it as total - deposit, which
    # would un-apply every payment and credit already settled against the invoice.
    update_data.pop("balance_due", None)
    settled = _settled_amount(inv)
    new_owed = (update_data.get("total", inv.total) or 0.0) - (update_data.get("deposit_amount", inv.deposit_amount) or 0.0)
    if inv.status != "Voided" and round(new_owed, 2) < settled:
        # Clamping the balance at zero would silently drop the excess from every later edit.
        raise HTTPException(
            status_code=400,
            detail="The invoice total can't be less than the payments and credits already applied to it.",
        )

    for field, value in update_data.items():
        setattr(inv, field, value)
    _apply_settled_balance(inv, settled)
    db.flush()

    if attachments_data is not None:
        # Replace all attachments with the submitted set
        for old_att in list(inv.attachments):
            db.delete(old_att)
        db.flush()
        for att_payload in attachments_data:
            db.add(InvoiceAttachment(invoice_id=inv.id, **att_payload))
        db.flush()

    if lines_data is not None:
        # Replace all lines
        for old_line in list(inv.lines):
            db.delete(old_line)
        db.flush()
        for line_payload in lines_data:
            line = InvoiceLine(invoice_id=inv.id, **line_payload)
            db.add(line)
        db.flush()
        # Refresh so inv.lines reflects the new lines before syncing
        db.refresh(inv)
    # Sync to transactions table
    txn = _sync_transaction(db, inv)
    db.flush()
    sync_register_on_update(db, txn)

    db.commit()
    db.refresh(inv)
    return _invoice_to_response(inv)


@router.delete("/{invoice_id}", status_code=204)
def delete_invoice(invoice_id: int, db: Session = DbSession) -> None:
    """Delete an invoice and its linked transaction."""
    inv = (
        db.query(Invoice)
        .filter(Invoice.id == invoice_id, Invoice.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")

    # Reverse auto-payments from credit memos before deleting
    if inv.transaction_id:
        _reverse_credit_auto_payments(db, inv.transaction_id)
        txn = db.query(Transaction).filter(Transaction.id == inv.transaction_id).first()
        if txn:
            sync_register_on_delete(db, txn)
            # Break the two links to this mirror row before deleting it. The document's
            # own `transaction_id` is a real FOREIGN KEY and nothing told SQLAlchemy the
            # document depends on its mirror, so the pair was flushed in table order and
            # the parent went first — every seeded invoice (28/28) and sales receipt
            # (4/4) was undeletable, while a freshly created one happened to flush the
            # other way round, which is why no gate ever saw it. `source_txn_id` carries
            # no constraint and so was left DANGLING instead.
            inv.transaction_id = None
            unlink_source_references(db, txn.id)
            db.flush()
            db.delete(txn)

    db.delete(inv)
    db.commit()


def _reverse_credit_auto_payments(db: Session, invoice_txn_id: int) -> None:
    """Reverse auto-payments from credit memos that applied to this invoice.

    Restores credit memo balance/status and voids the auto-payment transactions.
    """
    credit_app_lines = (
        db.query(TransactionLine)
        .filter(TransactionLine.description == f"credit_application:{invoice_txn_id}")
        .all()
    )
    auto_pay_ids = {tl.transaction_id for tl in credit_app_lines}
    if not auto_pay_ids:
        return

    auto_pays = (
        db.query(Transaction)
        .filter(Transaction.id.in_(auto_pay_ids), Transaction.status != "Voided")
        .all()
    )
    for ap in auto_pays:
        for tl in ap.lines:
            if tl.description and tl.description.startswith("credit_source:"):
                cm_txn_id_ref = int(tl.description.split(":")[1])
                cm_rec = db.query(CreditMemo).filter(CreditMemo.transaction_id == cm_txn_id_ref).first()
                if cm_rec and cm_rec.status != "Voided":
                    cm_rec.balance_due = round(float(cm_rec.balance_due or 0) + (tl.amount or 0), 2)
                    if float(cm_rec.balance_due) >= float(cm_rec.total):
                        cm_rec.status = "Unapplied"
                    elif float(cm_rec.balance_due) > 0:
                        cm_rec.status = "Partially applied"
                    cm_txn_rec = db.query(Transaction).filter(Transaction.id == cm_txn_id_ref).first()
                    if cm_txn_rec:
                        cm_txn_rec.balance_due = float(cm_rec.balance_due)
                        cm_txn_rec.status = cm_rec.status
        # Delete the auto-payment (since we're deleting, not voiding)
        sync_register_on_delete(db, ap)
        db.query(TransactionLine).filter(TransactionLine.transaction_id == ap.id).delete()
        db.delete(ap)
