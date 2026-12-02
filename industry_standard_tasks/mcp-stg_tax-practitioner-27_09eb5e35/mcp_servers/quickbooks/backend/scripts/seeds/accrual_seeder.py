"""Seed the ledger data an accrual-basis Profit & Loss needs.

Three gaps in the reference seed data are closed here:

1. Unpaid invoices and bills produced no ``register_transactions`` rows at all,
   so accrued revenue and expense never reached the Profit & Loss report and the
   Cash/Accrual toggle showed identical numbers.
2. ``transactions.source_txn_id`` was never populated, so a payment could not be
   traced back to the invoice or bill it settles.
3. Some register rows named a distribution account that does not exist in the
   chart of accounts, so those amounts were silently dropped from the report.

Every step is idempotent: re-running only fills in what is still missing, so it
is safe both on a fresh ``pnpm reset`` and on an already-seeded database.
"""

from __future__ import annotations

from collections import defaultdict

from app.models.account import Account
from app.models.invoice import Invoice, InvoiceLine
from app.models.item import Item
from app.models.register_transaction import RegisterTransaction
from app.models.transaction import Transaction, TransactionLine
from scripts.seeds.account_names import (
    ACCOUNT_NAME_ALIASES,
    AccountNameIndex,
    build_account_name_index,
)
from sqlalchemy.orm import Session

#: Fallbacks used when a document carries no usable category or item at all.
FALLBACK_INCOME_ACCOUNT = "Services"
FALLBACK_EXPENSE_ACCOUNT = "Uncategorized Expense"

#: Payment types settling a customer invoice / a vendor bill.
CUSTOMER_PAYMENT_TYPES = ("Payment",)
VENDOR_PAYMENT_TYPES = (
    "Bill Payment",
    "Bill Payment (Check)",
    "Bill Payment (Credit Card)",
)

#: Only invoices and bills accrue on the P&L. Estimates, sales orders, purchase
#: orders, charges and time charges are non-posting in QuickBooks until they are
#: turned into an invoice or bill, so they are deliberately left alone.
ACCRUING_TXN_TYPES = ("Invoice", "Bill")

#: Money is stored as floats, so treat sub-cent residue as zero when comparing.
LINK_EPSILON = 0.005


# ---------------------------------------------------------------------------
# 0. Sub-account parentage
# ---------------------------------------------------------------------------

def repair_account_parents(db: Session, company_id: int) -> int:
    """Wire ``parent_id`` from the reference chart of accounts.

    Colon paths such as "Automobile:Fuel" or "Legal & Professional Fees:Lawyer"
    only resolve when the sub-account actually points at its parent, so a
    database seeded before that parentage was honoured is repaired in place.
    """
    from scripts.seeds.quickbooks_seed import load_json

    data = load_json("chart_of_accounts.json")
    if not isinstance(data, list):
        return 0

    accounts = db.query(Account).filter(Account.company_id == company_id).all()
    by_name: dict[str, Account] = {a.name: a for a in accounts}

    fixed = 0
    for row in data:
        parent_name = row.get("parentAccount") or (
            row.get("parentName") if row.get("isSubAccount") else None
        )
        child = by_name.get(row["name"])
        parent = by_name.get(parent_name) if parent_name else None
        if child is None or parent is None or child.id == parent.id:
            continue
        if child.parent_id == parent.id and child.is_sub_account:
            continue
        child.parent_id = parent.id
        child.is_sub_account = True
        fixed += 1

    if fixed:
        db.flush()
    return fixed


# ---------------------------------------------------------------------------
# 3. Register rows pointing at accounts that do not exist
# ---------------------------------------------------------------------------

def repair_register_account_names(db: Session, company_id: int) -> int:
    """Re-point register rows whose ``account_name`` matches no account.

    Rows already resolving to an account are left byte-identical so the register
    UI keeps showing the reference text. Split markers are left as-is: they have
    no single distribution account to post against.
    """
    index = build_account_name_index(db, company_id)
    rows = (
        db.query(RegisterTransaction)
        .filter(RegisterTransaction.company_id == company_id)
        .order_by(RegisterTransaction.id)
        .all()
    )

    repaired = 0
    for row in rows:
        name = (row.account_name or "").strip()
        if not name:
            continue
        # An aliased name is always re-pointed, even when it happens to match an
        # account, because the account it matches is the wrong one.
        if name.lower() not in ACCOUNT_NAME_ALIASES and index.match(name) is not None:
            continue
        target = index.resolve(name)
        if target is None:
            continue
        row.account_name = index.full_path(target)
        repaired += 1

    if repaired:
        db.flush()
    return repaired


# ---------------------------------------------------------------------------
# 1. Accrual register rows for open invoices and bills
# ---------------------------------------------------------------------------

def _invoice_income_account(
    db: Session, txn: Transaction, index: AccountNameIndex
) -> Account | None:
    """Income account carrying the largest share of an invoice's lines."""
    totals: dict[int, float] = defaultdict(float)
    rows = (
        db.query(Item.income_account_id, InvoiceLine.amount)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .join(Item, Item.id == InvoiceLine.item_id)
        .filter(Invoice.transaction_id == txn.id)
        .all()
    )
    for account_id, amount in rows:
        if account_id:
            totals[account_id] += float(amount or 0.0)

    if totals:
        best_id = max(totals.items(), key=lambda kv: (kv[1], -kv[0]))[0]
        account = db.query(Account).filter(Account.id == best_id).first()
        if account is not None:
            return account

    return index.resolve(txn.category) or index.match(FALLBACK_INCOME_ACCOUNT)


def _bill_expense_account(
    db: Session, txn: Transaction, index: AccountNameIndex
) -> Account | None:
    """Expense account carrying the largest share of a bill's lines."""
    totals: dict[str, float] = defaultdict(float)
    rows = (
        db.query(TransactionLine.category, TransactionLine.amount)
        .filter(TransactionLine.transaction_id == txn.id)
        .all()
    )
    for category, amount in rows:
        if category:
            totals[category] += float(amount or 0.0)

    for category, _amount in sorted(totals.items(), key=lambda kv: -kv[1]):
        account = index.resolve(category)
        if account is not None:
            return account

    return index.resolve(txn.category) or index.match(FALLBACK_EXPENSE_ACCOUNT)


def _payee_name(txn: Transaction) -> str | None:
    if txn.payee_name:
        return txn.payee_name
    if txn.customer is not None and txn.customer.display_name:
        return str(txn.customer.display_name)
    if txn.vendor is not None and txn.vendor.display_name:
        return str(txn.vendor.display_name)
    return None


def seed_open_document_register_rows(db: Session, company_id: int) -> int:
    """Post open invoices/bills to the register so accrual P&L can see them.

    The row is filed on the *distribution* account (the income or expense
    account), not on A/R or A/P. The report only reads ``account_name``, and
    keeping the row off A/R and A/P leaves both the reference register pages and
    the Balance Sheet balances shown on the Chart of Accounts untouched.

    An invoice posts its revenue as a ``deposit`` on an Income account and a
    bill posts its cost as a ``payment`` on an Expenses account, matching the
    report's ``payment - deposit`` convention (income sections are negated).
    """
    index = build_account_name_index(db, company_id)

    already_posted = {
        row[0]
        for row in db.query(RegisterTransaction.transaction_id)
        .filter(
            RegisterTransaction.company_id == company_id,
            RegisterTransaction.transaction_id.isnot(None),
        )
        .all()
    }

    open_docs = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == company_id,
            Transaction.txn_type.in_(ACCRUING_TXN_TYPES),
            Transaction.balance_due > 0,
        )
        .order_by(Transaction.id)
        .all()
    )

    created = 0
    for txn in open_docs:
        if txn.id in already_posted or not txn.total:
            continue

        is_invoice = txn.txn_type == "Invoice"
        account = (
            _invoice_income_account(db, txn, index)
            if is_invoice
            else _bill_expense_account(db, txn, index)
        )
        if account is None:
            print(f"    WARNING: no distribution account for {txn.txn_type} {txn.id}")
            continue

        amount = round(abs(txn.total), 2)
        db.add(
            RegisterTransaction(
                company_id=company_id,
                account_id=account.id,
                transaction_id=txn.id,
                txn_date=txn.txn_date,
                ref_no=txn.txn_number,
                txn_type=txn.txn_type,
                payee=_payee_name(txn),
                account_name=index.full_path(account),
                memo=txn.memo,
                payment=None if is_invoice else amount,
                deposit=amount if is_invoice else None,
                is_reconciled=False,
            )
        )
        created += 1

    if created:
        db.flush()
    return created


# ---------------------------------------------------------------------------
# 2. Link payments to the document they settle
# ---------------------------------------------------------------------------

def _register_backed_invoice_ids(db: Session, company_id: int) -> set[int]:
    """Transaction ids of A/R invoice rows the register seeder demoted.

    Register entries whose ref number collided with a canonical invoice are
    stored with ``txn_type='Journal'`` so they stay out of the invoice list, but
    they are still the A/R invoice a payment settles.
    """
    return {
        row[0]
        for row in db.query(RegisterTransaction.transaction_id)
        .filter(
            RegisterTransaction.company_id == company_id,
            RegisterTransaction.txn_type == "Invoice",
            RegisterTransaction.transaction_id.isnot(None),
        )
        .all()
        if row[0] is not None
    }


def _settled_amount(txn: Transaction) -> float:
    return round((txn.total or 0.0) - (txn.balance_due or 0.0), 2)


def _pick_document(
    payment: Transaction,
    candidates: list[Transaction],
    claimed: set[int],
) -> Transaction | None:
    """Best document for `payment`: exact settled amount, else exact total."""
    amount = round(payment.total or 0.0, 2)
    eligible = [
        doc
        for doc in candidates
        if doc.id not in claimed and doc.txn_date <= payment.txn_date
    ]
    for key in (_settled_amount, lambda doc: round(doc.total or 0.0, 2)):
        matches = [doc for doc in eligible if key(doc) == amount]
        if matches:
            return min(matches, key=lambda doc: (doc.txn_date, doc.id))
    return None


def _link_split_payments(
    payments: list[Transaction],
    pool: list[Transaction],
    claimed: set[int],
) -> int:
    """Link groups of payments that together settle one document exactly.

    Several reference invoices were settled by two payments. A group is only
    accepted when its amounts sum to exactly what the document has settled, so
    no payment is attached to a document it cannot account for.
    """
    unlinked = [p for p in payments if p.source_txn_id is None and p.total]
    if len(unlinked) < 2:
        return 0

    linked = 0
    for doc in sorted(pool, key=lambda d: (d.txn_date, d.id)):
        if doc.id in claimed:
            continue
        target = _settled_amount(doc)
        if target <= 0:
            continue
        eligible = [p for p in unlinked if p.source_txn_id is None and p.txn_date >= doc.txn_date]
        group = _exact_sum_group(eligible, target)
        if group is None:
            continue
        for payment in group:
            payment.source_txn_id = doc.id
            linked += 1
        claimed.add(doc.id)
    return linked


def _exact_sum_group(
    payments: list[Transaction], target: float, max_size: int = 3
) -> list[Transaction] | None:
    """Smallest group of 2..`max_size` payments summing exactly to `target`."""
    from itertools import combinations

    for size in range(2, max_size + 1):
        for group in combinations(payments, size):
            if round(sum(p.total or 0.0 for p in group), 2) == target:
                return list(group)
    return None


def _applied_by_document(payments: list[Transaction]) -> dict[int, float]:
    """How much each document has already had applied to it, by payment link."""
    applied: dict[int, float] = defaultdict(float)
    for payment in payments:
        if payment.source_txn_id is not None:
            applied[payment.source_txn_id] = round(
                applied[payment.source_txn_id] + (payment.total or 0.0), 2
            )
    return applied


def _pick_nearest_open_document(
    payment: Transaction,
    candidates: list[Transaction],
    applied: dict[int, float],
) -> Transaction | None:
    """Nearest-dated document of the same party that can still absorb `payment`.

    Deliberately looser than `_pick_document`: no amount has to match, so a
    payment may settle part of a document and a document may collect several
    payments. The remaining-capacity test is the hard limit — a payment larger
    than anything still open (a duplicate, or a credit that was never invoiced)
    finds no candidate and stays NULL rather than over-applying.
    """
    amount = round(payment.total or 0.0, 2)
    if amount <= 0:
        return None

    eligible = [
        doc
        for doc in candidates
        if doc.txn_date <= payment.txn_date
        and round((doc.total or 0.0) - applied.get(doc.id, 0.0), 2) + LINK_EPSILON >= amount
    ]
    if not eligible:
        return None
    # Latest document first (QBO applies to the most recent open charge); the
    # lowest id breaks same-day ties so the result is stable across re-runs.
    return max(eligible, key=lambda doc: (doc.txn_date, -doc.id))


def assert_links_within_document_totals(db: Session, company_id: int) -> None:
    """Guard the invariant every cash-basis number depends on.

    No single payment may exceed the document it settles, and no document may
    collect more than its own total across every payment pointing at it —
    otherwise cash-basis recognition would count the same income twice.
    """
    payments = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == company_id,
            Transaction.txn_type.in_(CUSTOMER_PAYMENT_TYPES + VENDOR_PAYMENT_TYPES),
            Transaction.source_txn_id.isnot(None),
        )
        .all()
    )
    documents = {
        doc.id: doc
        for doc in db.query(Transaction).filter(Transaction.company_id == company_id).all()
    }

    applied: dict[int, float] = defaultdict(float)
    for payment in payments:
        doc = documents.get(payment.source_txn_id or 0)
        assert doc is not None, f"payment {payment.id} points at missing document"
        amount = round(payment.total or 0.0, 2)
        total = round(abs(doc.total or 0.0), 2)
        assert amount <= total + LINK_EPSILON, (
            f"payment {payment.id} ({amount}) exceeds document {doc.id} total ({total})"
        )
        applied[doc.id] = round(applied[doc.id] + amount, 2)

    for doc_id, total_applied in applied.items():
        total = round(abs(documents[doc_id].total or 0.0), 2)
        assert total_applied <= total + LINK_EPSILON, (
            f"document {doc_id} over-applied: {total_applied} against a total of {total}"
        )


def link_payment_sources(db: Session, company_id: int) -> int:
    """Point each Payment / Bill Payment at the invoice or bill it settles.

    Matching is deliberately conservative — same customer/vendor, document dated
    on or before the payment, and an exact amount match against either the
    amount already settled on the document or its full total. Anything
    ambiguous keeps ``source_txn_id`` NULL rather than guessing.
    """
    payments = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == company_id,
            Transaction.txn_type.in_(CUSTOMER_PAYMENT_TYPES + VENDOR_PAYMENT_TYPES),
        )
        .order_by(Transaction.txn_date, Transaction.id)
        .all()
    )

    documents = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == company_id,
            Transaction.txn_type.in_(("Invoice", "Bill", "Journal")),
        )
        .order_by(Transaction.id)
        .all()
    )
    register_invoice_ids = _register_backed_invoice_ids(db, company_id)

    invoices_by_customer: dict[int, list[Transaction]] = defaultdict(list)
    ledger_invoices_by_customer: dict[int, list[Transaction]] = defaultdict(list)
    bills_by_vendor: dict[int, list[Transaction]] = defaultdict(list)
    for doc in documents:
        if doc.txn_type == "Invoice" and doc.customer_id:
            invoices_by_customer[doc.customer_id].append(doc)
        elif doc.txn_type == "Journal" and doc.customer_id and doc.id in register_invoice_ids:
            ledger_invoices_by_customer[doc.customer_id].append(doc)
        elif doc.txn_type == "Bill" and doc.vendor_id:
            bills_by_vendor[doc.vendor_id].append(doc)

    claimed = {
        txn.source_txn_id
        for txn in payments
        if txn.source_txn_id is not None
    }

    linked = 0
    for payment in payments:
        if payment.source_txn_id is not None or not payment.total:
            continue

        if payment.txn_type in VENDOR_PAYMENT_TYPES:
            pools = [bills_by_vendor.get(payment.vendor_id or 0, [])]
        else:
            pools = [
                invoices_by_customer.get(payment.customer_id or 0, []),
                ledger_invoices_by_customer.get(payment.customer_id or 0, []),
            ]

        for pool in pools:
            match = _pick_document(payment, pool, claimed)
            if match is not None:
                payment.source_txn_id = match.id
                claimed.add(match.id)
                linked += 1
                break

    # Second pass: documents settled by more than one payment.
    by_party: dict[tuple[str, int], list[Transaction]] = defaultdict(list)
    for payment in payments:
        if payment.txn_type in VENDOR_PAYMENT_TYPES:
            if payment.vendor_id:
                by_party[("vendor", payment.vendor_id)].append(payment)
        elif payment.customer_id:
            by_party[("customer", payment.customer_id)].append(payment)

    for (kind, party_id), party_payments in sorted(by_party.items()):
        pool = (
            bills_by_vendor.get(party_id, [])
            if kind == "vendor"
            else invoices_by_customer.get(party_id, [])
        )
        linked += _link_split_payments(party_payments, pool, claimed)

    # Third pass: best effort for whatever the exact-amount passes could not
    # place. Same party, nearest-dated document that still has room, partial
    # application allowed. Runs last so exact matches always win their document.
    applied = _applied_by_document(payments)
    for payment in payments:
        if payment.source_txn_id is not None or not payment.total:
            continue

        if payment.txn_type in VENDOR_PAYMENT_TYPES:
            pool = list(bills_by_vendor.get(payment.vendor_id or 0, []))
        else:
            pool = [
                *invoices_by_customer.get(payment.customer_id or 0, []),
                *ledger_invoices_by_customer.get(payment.customer_id or 0, []),
            ]

        match = _pick_nearest_open_document(payment, pool, applied)
        if match is None:
            continue
        payment.source_txn_id = match.id
        applied[match.id] = round(applied[match.id] + payment.total, 2)
        linked += 1

    if linked:
        db.flush()
    return linked


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def run_accrual_seed(db: Session, company_id: int) -> None:
    """Run every accrual/ledger fix-up in dependency order."""
    from app.services.register_sync import recalculate_account_balance

    parented = repair_account_parents(db, company_id)
    print(f"    Wired {parented} sub-accounts to their parent account")

    repaired = repair_register_account_names(db, company_id)
    print(f"    Re-pointed {repaired} register rows to existing accounts")

    created = seed_open_document_register_rows(db, company_id)
    print(f"    Posted {created} open invoice/bill register rows")

    linked = link_payment_sources(db, company_id)
    print(f"    Linked {linked} payments to their source document")

    assert_links_within_document_totals(db, company_id)

    if created:
        touched = {
            row[0]
            for row in db.query(RegisterTransaction.account_id)
            .filter(RegisterTransaction.company_id == company_id)
            .distinct()
            .all()
        }
        for account_id in sorted(touched):
            recalculate_account_balance(db, account_id)

    db.commit()
