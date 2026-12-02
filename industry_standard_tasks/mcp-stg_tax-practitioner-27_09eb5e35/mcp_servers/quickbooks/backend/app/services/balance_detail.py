"""Row-level detail behind the Balance Sheet and the Profit and Loss.

Both detail reports list an account followed by the transactions that moved it,
with a running balance. They differ only in how a transaction is attributed to
an account:

- Balance Sheet Detail reads the register a row *lives in*
  (`register_transactions.account_id`), which is what sets that account's
  balance.
- Profit and Loss Detail reads the distribution account *named on* the row
  (`register_transactions.account_name`), matching `services/profit_and_loss.py`
  — line-level double entry does not exist in this data, so the name is the only
  link to the income or expense account.
"""

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.register_transaction import RegisterTransaction
from app.models.transaction import Transaction
from app.schemas.report_balance import DetailAccount, DetailGroup, DetailTransaction
from app.services.balance_sheet import (
    BALANCE_SHEET_TYPES,
    BANK,
    CREDIT_CARD,
    EQUITY,
    FIXED_ASSETS,
    LONG_TERM_LIABILITIES,
    OTHER_ASSETS,
    OTHER_CURRENT_ASSETS,
    OTHER_CURRENT_LIABILITIES,
    PAYABLE,
    RECEIVABLE,
    balances_as_of,
)
from app.services.profit_and_loss import (
    CREDIT_REGISTER_TYPES,
    JOURNAL_TXN_TYPE,
    SECTION_TYPES,
    line_distributions,
    needs_line_split,
    row_postings,
)

#: Balance Sheet Detail section per account type, in report order.
BALANCE_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Bank Accounts", (BANK,)),
    ("Accounts Receivable", (RECEIVABLE,)),
    ("Other Current Assets", (OTHER_CURRENT_ASSETS,)),
    ("Fixed Assets", (FIXED_ASSETS,)),
    ("Other Assets", (OTHER_ASSETS,)),
    ("Accounts Payable", (PAYABLE,)),
    ("Credit Cards", (CREDIT_CARD,)),
    ("Other Current Liabilities", (OTHER_CURRENT_LIABILITIES,)),
    ("Long-Term Liabilities", (LONG_TERM_LIABILITIES,)),
    ("Equity", (EQUITY,)),
)

#: Profit and Loss Detail sections, in report order.
PNL_GROUPS: tuple[str, ...] = (
    "Income",
    "Cost of Goods Sold",
    "Expenses",
    "Other Income",
    "Other Expenses",
)

#: Income-side sections are credit-balance, so their stored sign is flipped.
CREDIT_SECTIONS = frozenset({"Income", "Other Income"})


def full_name(account: Account, by_id: dict[int, Account]) -> str:
    """Hierarchical name, e.g. "Automobile:Fuel"."""
    parts: list[str] = []
    current: Account | None = account
    depth = 0
    while current and depth < 10:
        parts.insert(0, current.display_name or current.name)
        current = by_id.get(current.parent_id) if current.parent_id else None
        depth += 1
    return ":".join(parts)


def name_lookup(accounts: list[Account]) -> dict[str, int]:
    """Map both plain and colon-path account names to their account id."""
    by_id = {a.id: a for a in accounts}
    lookup: dict[str, int] = {}
    for account in accounts:
        # Plain name first so full paths win on collision.
        lookup.setdefault((account.display_name or account.name).lower(), account.id)
        # Sub-accounts store their path in `name`; forms send that spelling.
        lookup.setdefault(account.name.lower(), account.id)
    for account in accounts:
        lookup[full_name(account, by_id).lower()] = account.id
    return lookup


def day_before(iso_date: str) -> str:
    try:
        parsed = datetime.strptime(iso_date, "%Y-%m-%d")
    except ValueError:
        return iso_date
    return (parsed - timedelta(days=1)).strftime("%Y-%m-%d")


def _rows_in_window(
    db: Session, company_id: int, from_date: str, to_date: str
) -> list[RegisterTransaction]:
    return (
        db.query(RegisterTransaction)
        .filter(
            RegisterTransaction.company_id == company_id,
            RegisterTransaction.txn_date >= from_date,
            RegisterTransaction.txn_date <= to_date,
        )
        .order_by(RegisterTransaction.txn_date, RegisterTransaction.id)
        .all()
    )


def _txn_meta(
    db: Session, company_id: int
) -> dict[int, tuple[str | None, str | None]]:
    """Transaction id -> (location, class name), for the P&L Detail columns."""
    return {
        row[0]: (row[1], row[2])
        for row in db.query(
            Transaction.id, Transaction.location, Transaction.class_name
        )
        .filter(Transaction.company_id == company_id)
        .all()
    }


def _line(
    row: RegisterTransaction,
    amount: float,
    split: str | None,
    *,
    sided: bool = False,
    location: str | None = None,
    class_name: str | None = None,
) -> DetailTransaction:
    """
    One report line.

    `sided` splits `amount` across the Debit and Credit columns the Balance
    Sheet Detail carries; the P&L Detail shows neither.
    """
    value = round(amount, 2)
    return DetailTransaction(
        id=row.id,
        txn_date=row.txn_date,
        txn_type=row.txn_type,
        txn_number=row.ref_no,
        name=row.payee,
        memo=row.memo,
        split=split,
        debit=value if sided and value > 0 else None,
        credit=-value if sided and value < 0 else None,
        location=location,
        class_name=class_name,
        amount=value,
    )


def _account_detail(
    account: Account,
    display_name: str,
    lines: list[DetailTransaction],
    beginning: float,
) -> DetailAccount:
    running = beginning
    walked: list[DetailTransaction] = []
    for line in lines:
        running = round(running + line.amount, 2)
        walked.append(line.model_copy(update={"balance": running}))
    return DetailAccount(
        id=account.id,
        name=display_name,
        beginning_balance=round(beginning, 2),
        transactions=walked,
        total=round(sum(line.amount for line in walked), 2),
        ending_balance=running,
    )


def _grouped(
    groups: tuple[tuple[str, tuple[str, ...]], ...],
    accounts: list[Account],
    details: dict[int, DetailAccount],
) -> list[DetailGroup]:
    by_type: dict[str, list[Account]] = {}
    for account in accounts:
        by_type.setdefault(account.account_type, []).append(account)

    out: list[DetailGroup] = []
    for name, types in groups:
        members: list[DetailAccount] = []
        for account_type in types:
            for account in by_type.get(account_type, []):
                detail = details.get(account.id)
                if detail is not None:
                    members.append(detail)
        if not members:
            continue
        members.sort(key=lambda d: d.name.lower())
        out.append(
            DetailGroup(
                name=name,
                accounts=members,
                total=round(sum(d.total for d in members), 2),
            )
        )
    return out


def balance_sheet_detail(
    db: Session, company_id: int, from_date: str, to_date: str
) -> tuple[list[DetailGroup], float]:
    """Balance Sheet accounts with their register activity for the window."""
    accounts = (
        db.query(Account)
        .filter(
            Account.company_id == company_id,
            Account.is_active.is_(True),
            Account.account_type.in_(BALANCE_SHEET_TYPES),
        )
        .all()
    )
    by_id = {a.id: a for a in accounts}
    opening = balances_as_of(db, company_id, day_before(from_date))
    splits_by_account: dict[int, list[DetailTransaction]] = {}

    for row in _rows_in_window(db, company_id, from_date, to_date):
        if row.account_id not in by_id:
            continue
        amount = (row.deposit or 0.0) - (row.payment or 0.0)
        splits_by_account.setdefault(row.account_id, []).append(
            _line(row, amount, row.account_name, sided=True)
        )

    details: dict[int, DetailAccount] = {}
    for account in accounts:
        lines = splits_by_account.get(account.id, [])
        beginning = opening.get(account.id, 0.0)
        if not lines and beginning == 0:
            continue
        details[account.id] = _account_detail(
            account, full_name(account, by_id), lines, beginning
        )

    groups = _grouped(BALANCE_GROUPS, accounts, details)
    return groups, round(sum(g.total for g in groups), 2)


def profit_and_loss_detail(
    db: Session, company_id: int, from_date: str, to_date: str
) -> tuple[list[DetailGroup], float]:
    """Income and expense accounts with the transactions posted to them."""
    all_accounts = (
        db.query(Account)
        .filter(Account.company_id == company_id, Account.is_active.is_(True))
        .all()
    )
    by_id = {a.id: a for a in all_accounts}
    lookup = name_lookup(all_accounts)
    register_types = {a.id: a.account_type for a in all_accounts}
    pnl_types = {t for types in SECTION_TYPES.values() for t in types}
    pnl_accounts = [a for a in all_accounts if a.account_type in pnl_types]
    section_of = {
        account_type: section
        for section, types in SECTION_TYPES.items()
        for account_type in types
    }

    meta = _txn_meta(db, company_id)
    rows = _rows_in_window(db, company_id, from_date, to_date)
    resolved = [lookup.get((row.account_name or "").lower()) for row in rows]
    # Splits post through their transaction's lines, exactly as the summary does.
    split_txn_ids = {
        row.transaction_id
        for row, account_id in zip(rows, resolved, strict=True)
        if row.transaction_id is not None
        and (row.txn_type == JOURNAL_TXN_TYPE or needs_line_split(account_id, row.account_id))
    }
    distributions = line_distributions(db, split_txn_ids, all_accounts, lookup)
    expanded: set[int] = set()
    lines_by_account: dict[int, list[DetailTransaction]] = {}
    for row, resolved_id in zip(rows, resolved, strict=True):
        raw = (row.payment or 0.0) - (row.deposit or 0.0)
        if register_types.get(row.account_id) in CREDIT_REGISTER_TYPES:
            # Liability registers record the expense as a balance increase.
            raw = -raw
        postings = row_postings(
            raw, resolved_id, row.account_id, row.transaction_id, row.txn_type,
            distributions, expanded,
        )
        register = by_id.get(row.account_id)
        split = full_name(register, by_id) if register else None
        location, class_name = (
            meta.get(row.transaction_id, (None, None))
            if row.transaction_id is not None
            else (None, None)
        )
        for account_id, posted in postings:
            target = by_id.get(account_id)
            if target is None or target.account_type not in pnl_types:
                continue
            amount = -posted if section_of[target.account_type] in CREDIT_SECTIONS else posted
            lines_by_account.setdefault(target.id, []).append(
                _line(row, amount, split, location=location, class_name=class_name)
            )

    details: dict[int, DetailAccount] = {
        account.id: _account_detail(
            account, full_name(account, by_id), lines_by_account[account.id], 0.0
        )
        for account in pnl_accounts
        if account.id in lines_by_account
    }

    groups = _grouped(
        tuple((name, SECTION_TYPES[name]) for name in PNL_GROUPS),
        pnl_accounts,
        details,
    )
    net = 0.0
    for group in groups:
        net += group.total if group.name in CREDIT_SECTIONS else -group.total
    return groups, round(net, 2)
