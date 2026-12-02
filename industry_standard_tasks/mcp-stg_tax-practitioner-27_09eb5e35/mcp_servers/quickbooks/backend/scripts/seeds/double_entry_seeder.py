"""Give the seeded ledger real double-entry postings.

Four defects left the accountant reports (Journal, Trial Balance, General
Ledger, Transaction Detail by Account) and the Balance Sheet unable to balance:

1. ``transaction_lines.account_id`` was NULL on every row. The distribution
   account lived only in the sibling ``category`` string, so no line carried a
   foreign key to the account it posts against.
2. ``seed_open_document_register_rows`` filed each open invoice/bill register
   row *on its own distribution account* — a register on "Sales of Product
   Income" whose ``account_name`` is also "Sales of Product Income". The report
   layer derives its two postings from the register account and the
   distribution account, so a row naming the same account on both sides yields
   a single posting with no contra side.
3. The inventory opening-balance row named its own asset account as the
   distribution, so it too posted one-sided.
4. ``register_transactions`` held exactly one row per transaction. The
   counter-account was only *named* in ``account_name``, never posted as a row,
   so a transfer between two balance-sheet accounts moved one account's balance
   and not the other's. The Profit & Loss report reads the named account
   directly, so a row naming an income or expense account still reported both
   sides — but nothing reads ``account_name`` for the Balance Sheet, which is
   built from register rows alone. The Balance Sheet was out by exactly the
   rows whose named account is another balance-sheet account.

(2) and (3) are repaired by re-filing the row rather than by rewriting the
amounts: an invoice belongs on the Accounts Receivable register and a bill on
the Accounts Payable register, with the income/expense account staying in
``account_name`` as the distribution. The signed amount the Profit & Loss
report reads (``payment - deposit``, negated on a liability register) is
preserved exactly, so P&L, and every report derived from it, is unchanged.

(4) is repaired by :func:`seed_contra_register_rows`, which posts the missing
side as a real row on the named account. The rule for deriving it lives in
``app.services.double_entry`` so that the live register sync applies the same
definition when a transaction is edited through the app.

What is deliberately *not* touched: the five reference register rows whose
``account_name`` is ``-Split-``. They come straight from
``seed_data/register_transactions.json``, carry no transaction lines, no
invoice lines and no category anywhere in the database, and QuickBooks itself
displays "-Split-" in the register. Their second side cannot be derived without
inventing accounts, so they are left one-sided and reported instead.

Contra ``transaction_lines`` are likewise not synthesised. Those rows are
rendered directly as detail lines by ``activity_reports.purchase_line_map``
(Expenses by Vendor Detail, Transaction List with Splits, ...), so adding a
balancing line to each transaction would corrupt reports that currently work.

Every step is idempotent and safe to re-run on an already-seeded database.
"""

from __future__ import annotations

from app.models.account import Account
from app.models.item import Item
from app.models.register_transaction import RegisterTransaction
from app.models.transaction import Transaction, TransactionLine
from app.services.double_entry import (
    ContraIndex,
    build_contra_row,
    contra_account_id,
    contra_columns,
    register_columns,
    signed_amount,
)
from scripts.seeds.account_names import AccountNameIndex, build_account_name_index
from sqlalchemy.orm import Session

#: Account types that can never host a register in QuickBooks. A register row
#: filed on one of these is a seeding artefact, not reference data.
PROFIT_AND_LOSS_TYPES = frozenset(
    {
        "Income",
        "Other Income",
        "Expenses",
        "Other Expense",
        "Other Expenses",
        "Cost of Goods Sold",
    }
)

#: Control account a document is carried on until it is settled.
CONTROL_ACCOUNT_BY_TXN_TYPE: dict[str, str] = {
    "Invoice": "Accounts Receivable (A/R)",
    "Bill": "Accounts Payable (A/P)",
}

#: Register rows recording an account's opening balance. Their contra side is
#: Opening Balance Equity — the convention the reference data already uses for
#: the Savings opening balance.
OPENING_BALANCE_TXN_TYPES = frozenset({"Inventory Starting Value", "Opening Balance"})
OPENING_BALANCE_EQUITY = "Opening Balance Equity"

#: Document types whose item lines post to the item's income account; anything
#: else posts to its expense account.
INCOME_SIDE_TXN_TYPES = frozenset(
    {
        "Invoice",
        "Sales Receipt",
        "Credit Memo",
        "Estimate",
        "Sales Order",
        "Refund",
        "Refund Receipt",
        "Charge",
        "Credit",
        "Time Charge",
        "Billable Expense Charge",
    }
)


# ---------------------------------------------------------------------------
# 1. Re-file document register rows onto their control account
# ---------------------------------------------------------------------------


def refile_document_register_rows(db: Session, company_id: int) -> tuple[int, set[int]]:
    """Move invoice/bill register rows off the account they distribute to.

    A register row only produces a debit *and* a credit when the register it
    lives on differs from the account named in ``account_name``. Rows filed on
    their own distribution account are moved onto A/R (invoices) or A/P
    (bills), which is where QuickBooks carries an open document anyway.

    Returns the number of rows moved and every account id whose register
    contents changed, so the caller can bring ``Account.balance`` back in step
    — including the accounts a row was moved *off*, which would otherwise keep
    a phantom balance.
    """
    index = build_account_name_index(db, company_id)
    accounts = {
        account.id: account
        for account in db.query(Account).filter(Account.company_id == company_id).all()
    }
    controls: dict[str, Account | None] = {
        txn_type: index.match(name)
        for txn_type, name in CONTROL_ACCOUNT_BY_TXN_TYPE.items()
    }

    rows = (
        db.query(RegisterTransaction)
        .filter(RegisterTransaction.company_id == company_id)
        .order_by(RegisterTransaction.id)
        .all()
    )

    moved = 0
    touched: set[int] = set()
    for row in rows:
        register = accounts.get(row.account_id)
        if register is None or register.account_type not in PROFIT_AND_LOSS_TYPES:
            continue

        distribution = index.resolve(row.account_name)
        if distribution is None or distribution.id != row.account_id:
            continue

        control = controls.get(row.txn_type)
        if control is None:
            print(
                f"    WARNING: no control account for register row {row.id} "
                f"({row.txn_type}); left one-sided"
            )
            continue

        signed = signed_amount(row.payment, row.deposit, register.account_type)
        touched.add(row.account_id)
        row.account_id = control.id
        row.payment, row.deposit = register_columns(signed, control.account_type)
        touched.add(control.id)
        moved += 1

    if moved:
        db.flush()
    return moved, touched


# ---------------------------------------------------------------------------
# 2. Opening-balance rows need an equity contra
# ---------------------------------------------------------------------------


def repair_opening_balance_contra(db: Session, company_id: int) -> int:
    """Point self-referencing opening-balance rows at Opening Balance Equity.

    Only rows that name their own register account are touched; reference rows
    that already name a contra keep their text byte-identical.
    """
    index = build_account_name_index(db, company_id)
    equity = index.match(OPENING_BALANCE_EQUITY)
    if equity is None:
        print(f"    WARNING: no '{OPENING_BALANCE_EQUITY}' account; skipping")
        return 0

    rows = (
        db.query(RegisterTransaction)
        .filter(
            RegisterTransaction.company_id == company_id,
            RegisterTransaction.txn_type.in_(sorted(OPENING_BALANCE_TXN_TYPES)),
        )
        .order_by(RegisterTransaction.id)
        .all()
    )

    repaired = 0
    for row in rows:
        distribution = index.resolve(row.account_name)
        if distribution is None or distribution.id != row.account_id:
            continue
        row.account_name = index.full_path(equity)
        repaired += 1

    if repaired:
        db.flush()
    return repaired


# ---------------------------------------------------------------------------
# 3. Line-level account foreign keys
# ---------------------------------------------------------------------------


def _item_accounts(db: Session, company_id: int) -> dict[int, tuple[int | None, int | None]]:
    """Item id -> (income account id, expense account id)."""
    return {
        item.id: (item.income_account_id, item.expense_account_id)
        for item in db.query(Item).filter(Item.company_id == company_id).all()
    }


def _line_account(
    line: TransactionLine,
    txn: Transaction,
    index: AccountNameIndex,
    item_accounts: dict[int, tuple[int | None, int | None]],
    accounts: dict[int, Account],
) -> Account | None:
    """Resolve the account a transaction line posts against.

    The line's own category wins, then the item's income/expense account for
    the side of the ledger the document sits on, then the transaction-level
    category. Anything still unresolved is left NULL rather than guessed.
    """
    account = index.resolve(line.category)
    if account is not None:
        return account

    if line.item_id is not None:
        income_id, expense_id = item_accounts.get(line.item_id, (None, None))
        account_id = (
            income_id if txn.txn_type in INCOME_SIDE_TXN_TYPES else expense_id
        )
        if account_id is not None and account_id in accounts:
            return accounts[account_id]

    return index.resolve(txn.category)


def populate_transaction_line_accounts(
    db: Session, company_id: int
) -> tuple[int, list[int]]:
    """Fill ``transaction_lines.account_id`` from the data already on the row.

    Returns the number of lines linked and the ids of the lines that could not
    be resolved to an account.
    """
    index = build_account_name_index(db, company_id)
    accounts = {
        account.id: account
        for account in db.query(Account).filter(Account.company_id == company_id).all()
    }
    item_accounts = _item_accounts(db, company_id)

    rows = (
        db.query(TransactionLine, Transaction)
        .join(Transaction, Transaction.id == TransactionLine.transaction_id)
        .filter(Transaction.company_id == company_id)
        .order_by(TransactionLine.id)
        .all()
    )

    linked = 0
    unresolved: list[int] = []
    for line, txn in rows:
        if line.account_id is not None:
            continue
        account = _line_account(line, txn, index, item_accounts, accounts)
        if account is None:
            unresolved.append(line.id)
            continue
        line.account_id = account.id
        linked += 1

    if linked:
        db.flush()
    return linked, unresolved


# ---------------------------------------------------------------------------
# 4. The missing second side of each entry
# ---------------------------------------------------------------------------


def seed_contra_register_rows(
    db: Session, company_id: int
) -> tuple[int, int, set[int]]:
    """Post the counter-row every balance-sheet transfer was missing.

    A row naming another balance-sheet account records only half the movement:
    a Bill Payment drawn on Checking and naming "Accounts Payable (A/P)" reduces
    the bank balance but never the payable. The contra row mirrors it — the two
    accounts swap places and the amount changes side — so the pair nets to zero
    and both registers move.

    Rows naming an income or expense account are left alone: those accounts host
    no register, and the Profit & Loss report already reads their side straight
    off ``account_name``.

    Returns the rows posted, the rows corrected, and every account id whose
    register changed, so the caller can bring ``Account.balance`` back in step.
    """
    index = ContraIndex(db, company_id)
    rows = (
        db.query(RegisterTransaction)
        .filter(RegisterTransaction.company_id == company_id)
        .order_by(RegisterTransaction.id)
        .all()
    )
    sides: dict[int, dict[int, RegisterTransaction]] = {}
    for row in rows:
        if row.transaction_id is not None:
            sides.setdefault(row.transaction_id, {})[row.account_id] = row

    posted = 0
    corrected = 0
    touched: set[int] = set()
    for row in rows:
        contra_id = contra_account_id(row, index)
        if contra_id is None:
            continue

        # Idempotency: the side may already be on file, either because this
        # seeder has run before or because the reference data supplied it.
        on_file = sides.setdefault(row.transaction_id, {})  # type: ignore[arg-type]
        existing = on_file.get(contra_id)
        if existing is None:
            on_file[contra_id] = build_contra_row(row, contra_id, index)
            db.add(on_file[contra_id])
            touched.add(contra_id)
            posted += 1
            continue

        # Re-running has to converge, not just stop: a contra posted by an
        # earlier run under a stale sign rule is rewritten in place. Only rows
        # this seeder could have added — appended *after* the row they mirror —
        # are eligible, so reference data is never rewritten.
        if existing.id is None or existing.id <= row.id:
            continue
        columns = contra_columns(row, contra_id, index)
        if (existing.payment, existing.deposit) == columns:
            continue
        existing.payment, existing.deposit = columns
        touched.add(contra_id)
        corrected += 1

    if posted or corrected:
        db.flush()
    return posted, corrected, touched


# ---------------------------------------------------------------------------
# Diagnostics
# ---------------------------------------------------------------------------


def one_sided_register_rows(db: Session, company_id: int) -> list[RegisterTransaction]:
    """Register rows that still yield a single posting, newest defect first.

    A row is one-sided when its ``account_name`` resolves to nothing (a split
    marker) or to the register account it already sits on.
    """
    index = build_account_name_index(db, company_id)
    accounts = {
        account.id: account
        for account in db.query(Account).filter(Account.company_id == company_id).all()
    }

    one_sided: list[RegisterTransaction] = []
    for row in (
        db.query(RegisterTransaction)
        .filter(RegisterTransaction.company_id == company_id)
        .order_by(RegisterTransaction.id)
        .all()
    ):
        register = accounts.get(row.account_id)
        if register is None:
            continue
        if signed_amount(row.payment, row.deposit, register.account_type) == 0:
            continue
        distribution = index.match((row.account_name or "").strip())
        if distribution is None or distribution.id == row.account_id:
            one_sided.append(row)
    return one_sided


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def run_double_entry_seed(db: Session, company_id: int) -> None:
    """Repair line-level and register-level double entry, then commit."""
    from app.services.register_sync import recalculate_account_balance

    linked, unresolved = populate_transaction_line_accounts(db, company_id)
    print(f"    Linked {linked} transaction lines to their posting account")
    if unresolved:
        print(
            f"    {len(unresolved)} line(s) carry neither a category nor an item "
            f"account and stay unlinked: {unresolved}"
        )

    moved, touched = refile_document_register_rows(db, company_id)
    print(f"    Re-filed {moved} document register rows onto A/R / A/P")

    repaired = repair_opening_balance_contra(db, company_id)
    print(f"    Gave {repaired} opening-balance rows an equity contra")

    # Must follow the re-filing above: it decides which register each row sits
    # on, and the contra row is derived from that.
    posted, corrected, contra_touched = seed_contra_register_rows(db, company_id)
    print(f"    Posted {posted} contra register rows (the missing second side)")
    if corrected:
        print(f"    Corrected {corrected} contra register row(s) already on file")

    for account_id in sorted(touched | contra_touched):
        recalculate_account_balance(db, account_id)

    remaining = one_sided_register_rows(db, company_id)
    if remaining:
        print(
            f"    {len(remaining)} reference register row(s) remain one-sided "
            "(-Split- with no line detail anywhere): "
            + ", ".join(f"#{row.id} {row.txn_type} {row.txn_date}" for row in remaining)
        )

    db.commit()
