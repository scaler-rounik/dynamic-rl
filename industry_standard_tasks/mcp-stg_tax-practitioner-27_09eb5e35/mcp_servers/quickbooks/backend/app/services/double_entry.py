"""The second side of a register entry.

``register_transactions`` was seeded single-entry: one row per transaction, with
the counter-account only *named* in ``account_name`` and never posted as a row
of its own. A transfer between two balance-sheet accounts therefore moved one
account's balance and not the other's, so the Balance Sheet could not balance.

This module owns the rule for deriving that missing row — the *contra row* — so
that the seeder and the live register sync agree on exactly one definition.

Sign convention (the one ``profit_and_loss.py`` established, reused here rather
than restated): a register row's signed amount is ``payment - deposit``, negated
on a liability register where the expense is the balance *increase*. A contra
row must carry the negation of the signed amount of the row it mirrors, so that
the pair nets to zero and the ledger balances.

Only balance-sheet accounts get a contra row. Income and expense accounts host
no register in QuickBooks, and their side of the entry is already reported —
the Profit & Loss report reads it straight off ``account_name``.
"""

from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.register_transaction import RegisterTransaction
from app.services.balance_sheet import BALANCE_SHEET_TYPES
from app.services.profit_and_loss import (
    CREDIT_REGISTER_TYPES,
    _full_name,
    _name_lookup,
)

#: Registers whose balance grows in the `deposit` column.
#:
#: `profit_and_loss.py` lists the liability registers. Equity belongs with them
#: — a credit increases it, and `balance_sheet.py` reads every account as
#: `deposit - payment`, which it documents as "a credit-positive figure for
#: liabilities *and equity*". The omission there was unreachable: no register
#: row had ever sat on an equity account, because the contra side of an opening
#: balance was never posted. It is reachable now, so the set is completed here
#: rather than in the P&L module, whose own use of it is unaffected (no equity
#: account is ever a profit-and-loss distribution).
CREDIT_REGISTER_TYPES_WITH_EQUITY = CREDIT_REGISTER_TYPES | {"Equity"}


def signed_amount(
    payment: float | None, deposit: float | None, account_type: str
) -> float:
    """The signed amount the reports read off a register row.

    Positive debits the *distribution* account named in ``account_name``. On a
    liability register the expense is the balance increase (``deposit``), so the
    raw column difference is negated.
    """
    raw = (payment or 0.0) - (deposit or 0.0)
    return -raw if account_type in CREDIT_REGISTER_TYPES_WITH_EQUITY else raw


def register_columns(
    signed: float, account_type: str
) -> tuple[float | None, float | None]:
    """Inverse of :func:`signed_amount`: the ``(payment, deposit)`` columns.

    The columns depend on the register the row sits on, so the same signed
    amount lands in different columns on a bank and on a credit card.
    """
    raw = round(
        -signed if account_type in CREDIT_REGISTER_TYPES_WITH_EQUITY else signed, 2
    )
    if raw > 0:
        return (raw, None)
    if raw < 0:
        return (None, -raw)
    return (None, None)


class ContraIndex:
    """Accounts keyed the way a register row's ``account_name`` addresses them.

    Resolution deliberately mirrors the report layer exactly — plain name or
    colon path, no fuzzy fallbacks — because a contra row is only useful if it
    lands on the account the reports would otherwise have synthesised.
    """

    def __init__(self, db: Session, company_id: int) -> None:
        accounts = (
            db.query(Account)
            .filter(Account.company_id == company_id, Account.is_active.is_(True))
            .all()
        )
        by_id = {a.id: a for a in accounts}
        self._lookup = _name_lookup(accounts)
        self._full: dict[int, str] = {
            a.id: _full_name(a, by_id) for a in accounts
        }
        self._types: dict[int, str] = {a.id: a.account_type for a in accounts}

    def resolve(self, name: str | None) -> int | None:
        """Account id for a plain name or colon path, or None when unknown."""
        return self._lookup.get(name.strip().lower()) if name else None

    def full_path(self, account_id: int) -> str | None:
        return self._full.get(account_id)

    def account_type(self, account_id: int) -> str:
        return self._types.get(account_id, "")

    def hosts_register(self, account_id: int) -> bool:
        """Whether the account is one a register row can legitimately sit on."""
        return self._types.get(account_id, "") in BALANCE_SHEET_TYPES


def contra_account_id(row: RegisterTransaction, index: ContraIndex) -> int | None:
    """The account ``row``'s missing second side belongs on, or None.

    None when the row names no resolvable account (``-Split-``), names its own
    register, names a profit-and-loss account (which hosts no register), carries
    no amount, or is not tied to a transaction the two sides can be paired by.
    """
    if row.transaction_id is None:
        return None
    target = index.resolve(row.account_name)
    if target is None or target == row.account_id:
        return None
    if not index.hosts_register(target):
        return None
    if signed_amount(row.payment, row.deposit, index.account_type(row.account_id)) == 0:
        return None
    return target


def contra_columns(
    row: RegisterTransaction, contra_id: int, index: ContraIndex
) -> tuple[float | None, float | None]:
    """The ``(payment, deposit)`` a contra row on ``contra_id`` must carry."""
    signed = signed_amount(
        row.payment, row.deposit, index.account_type(row.account_id)
    )
    return register_columns(-signed, index.account_type(contra_id))


def build_contra_row(
    row: RegisterTransaction, contra_id: int, index: ContraIndex
) -> RegisterTransaction:
    """A contra row mirroring ``row``: the two accounts swap sides."""
    payment, deposit = contra_columns(row, contra_id, index)
    return RegisterTransaction(
        company_id=row.company_id,
        account_id=contra_id,
        transaction_id=row.transaction_id,
        txn_date=row.txn_date,
        ref_no=row.ref_no,
        txn_type=row.txn_type,
        payee=row.payee,
        account_name=index.full_path(row.account_id),
        memo=row.memo,
        payment=payment,
        deposit=deposit,
        is_reconciled=False,
    )


def rows_for_transaction(
    db: Session, transaction_id: int
) -> list[RegisterTransaction]:
    """Every register row belonging to a transaction, oldest first."""
    return (
        db.query(RegisterTransaction)
        .filter(RegisterTransaction.transaction_id == transaction_id)
        .order_by(RegisterTransaction.id)
        .all()
    )


def sync_contra_row(db: Session, row: RegisterTransaction) -> set[int]:
    """Bring the contra side of ``row``'s entry back in step after ``row`` changed.

    Creates, re-points or removes the contra row so the entry always has exactly
    the sides it should, and returns every account id whose register contents
    moved, so the caller can recalculate those balances.
    """
    if row.transaction_id is None:
        return set()

    index = ContraIndex(db, row.company_id)
    contra_id = contra_account_id(row, index)
    others = [
        other
        for other in rows_for_transaction(db, row.transaction_id)
        if other.id != row.id
    ]

    touched: set[int] = set()
    keep = others.pop(0) if (contra_id is not None and others) else None
    for stale in others:
        touched.add(stale.account_id)
        db.delete(stale)

    if contra_id is None:
        db.flush()
        return touched

    if keep is None:
        db.add(build_contra_row(row, contra_id, index))
    else:
        touched.add(keep.account_id)
        keep.account_id = contra_id
        keep.txn_date = row.txn_date
        keep.ref_no = row.ref_no
        keep.txn_type = row.txn_type
        keep.payee = row.payee
        keep.account_name = index.full_path(row.account_id)
        keep.memo = row.memo
        keep.payment, keep.deposit = contra_columns(row, contra_id, index)
    touched.add(contra_id)
    db.flush()
    return touched


def sides_by_transaction(
    rows: list[RegisterTransaction],
) -> dict[int, set[int]]:
    """Transaction id -> the account ids that actually hold a row for it.

    The report layer uses this to tell a real posting from one it would have to
    synthesise, so that an entry with both sides on file is not counted twice.
    """
    sides: dict[int, set[int]] = {}
    for row in rows:
        if row.transaction_id is not None:
            sides.setdefault(row.transaction_id, set()).add(row.account_id)
    return sides
