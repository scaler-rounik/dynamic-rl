"""Profit and Loss report computation."""

from datetime import datetime, timedelta

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.item import Item
from app.models.register_transaction import RegisterTransaction
from app.models.transaction import Transaction, TransactionLine
from app.schemas.report import PnlAccountNode, PnlColumn, PnlSection
from app.services.pnl_columns import (
    TOTAL_KEY,
    ColumnResolver,
    build_column_resolver,
    ordered_columns,
)
from app.services.pnl_recognition import RecognitionSchedule

#: Amounts keyed by column key (see `pnl_columns.TOTAL_KEY` for the grand total).
ColumnMap = dict[str, float]

#: Account types that make up each P&L section, in report order.
SECTION_TYPES: dict[str, tuple[str, ...]] = {
    "Income": ("Income",),
    "Cost of Goods Sold": ("Cost of Goods Sold",),
    "Expenses": ("Expenses",),
    "Other Income": ("Other Income",),
    "Other Expenses": ("Other Expense", "Other Expenses"),
}

#: Income-side sections are credit-balance, so their stored sign is flipped.
CREDIT_SECTIONS = frozenset({"Income", "Other Income"})

#: Sections summed into the report's income and expense figures.
INCOME_SECTIONS: tuple[str, ...] = ("Income", "Other Income")
EXPENSE_SECTIONS: tuple[str, ...] = ("Cost of Goods Sold", "Expenses", "Other Expenses")

#: An open-ended window, for callers that want everything on record.
EPOCH = "0001-01-01"
FOREVER = "9999-12-31"

#: Registers whose balance grows in the deposit column. On a bank register money
#: leaving via `payment` is the expense; on a liability register it is the
#: liability *increase* (`deposit`) — a Bill or Credit Card Charge — while
#: `payment` is a credit reducing the expense.
CREDIT_REGISTER_TYPES = frozenset(
    {
        "Accounts payable (A/P)",
        "Credit Card",
        "Other Current Liabilities",
        "Long Term Liabilities",
    }
)


def period_label(from_date: str | None, to_date: str | None) -> str:
    """
    Label the period the way QBO does:

    - "June 2026" for a single whole month
    - "October-December, 2026" for whole months within one year
    - "January 5 - June 30, 2026" for partial months
    """
    if not from_date and not to_date:
        return "All Dates"
    if not from_date:
        return f"Through {to_date}"
    if not to_date:
        try:
            return f"Since {datetime.strptime(from_date, '%Y-%m-%d').strftime('%B %-d, %Y')}"
        except ValueError:
            return f"Since {from_date}"

    try:
        start = datetime.strptime(from_date, "%Y-%m-%d")
        end = datetime.strptime(to_date, "%Y-%m-%d")
    except ValueError:
        return f"{from_date} - {to_date}"

    starts_month = start.day == 1
    ends_month = (end + timedelta(days=1)).month != end.month
    whole_months = starts_month and ends_month

    if whole_months and start.year == end.year:
        if start.month == end.month:
            return start.strftime("%B %Y")
        return f"{start.strftime('%B')}-{end.strftime('%B, %Y')}"
    if whole_months:
        return f"{start.strftime('%B %Y')} - {end.strftime('%B %Y')}"
    if start.year == end.year:
        return f"{start.strftime('%B %-d')} - {end.strftime('%B %-d, %Y')}"
    return f"{start.strftime('%B %-d, %Y')} - {end.strftime('%B %-d, %Y')}"


def _full_name(account: Account, by_id: dict[int, Account]) -> str:
    """Hierarchical name, e.g. "Automobile:Fuel"."""
    parts: list[str] = []
    current: Account | None = account
    depth = 0
    while current and depth < 10:
        parts.insert(0, current.display_name or current.name)
        current = by_id.get(current.parent_id) if current.parent_id else None
        depth += 1
    return ":".join(parts)


def _name_lookup(accounts: list[Account]) -> dict[str, int]:
    """Map plain, stored and colon-path account names to their account id."""
    by_id = {a.id: a for a in accounts}
    lookup: dict[str, int] = {}
    for account in accounts:
        # Plain name first so full paths win on collision.
        lookup.setdefault((account.display_name or account.name).lower(), account.id)
        # Forms send the stored `name`, which for sub-accounts is its own path
        # ("Job Materials:Decks and Patios") and matches neither key above.
        lookup.setdefault(account.name.lower(), account.id)
    for account in accounts:
        lookup[_full_name(account, by_id).lower()] = account.id
    return lookup


#: Documents whose item lines post to the item's income account first.
_SALES_TXN_TYPES = frozenset(
    {"Invoice", "Sales Receipt", "Credit Memo", "Refund", "Refund Receipt", "Charge", "Credit"}
)
_PNL_ACCOUNT_TYPES = frozenset(t for types in SECTION_TYPES.values() for t in types)
_IN_CHUNK = 500


def needs_line_split(resolved_id: int | None, register_account_id: int | None) -> bool:
    """A row naming no account, a split, or only its own register posts through its lines."""
    return resolved_id is None or resolved_id == register_account_id


def line_distributions(
    db: Session, txn_ids: set[int], accounts: list[Account], lookup: dict[str, int]
) -> dict[int, list[tuple[int, float]]]:
    """
    Transaction id -> [(P&L account id, line amount)] for lines that name one.

    A split register row carries "-Split-" (and an invoice row only its own A/R
    account), so the income or expense side lives on the transaction's lines: an
    account, a category name, or an item whose income/expense account applies.
    """
    by_id = {a.id: a for a in accounts}
    pnl_ids = {a.id for a in accounts if a.account_type in _PNL_ACCOUNT_TYPES}
    ids = sorted(txn_ids)
    lines: list[tuple[int, int | None, str | None, int | None, float | None]] = []
    txn_types: dict[int, str] = {}
    for start in range(0, len(ids), _IN_CHUNK):
        chunk = ids[start : start + _IN_CHUNK]
        lines.extend(
            (row[0], row[1], row[2], row[3], row[4])
            for row in db.query(
                TransactionLine.transaction_id,
                TransactionLine.account_id,
                TransactionLine.category,
                TransactionLine.item_id,
                TransactionLine.amount,
            ).filter(TransactionLine.transaction_id.in_(chunk))
        )
        txn_types.update(
            (row[0], row[1])
            for row in db.query(Transaction.id, Transaction.txn_type).filter(Transaction.id.in_(chunk))
        )

    item_ids = {line[3] for line in lines if line[3] is not None}
    item_names = {line[2].strip() for line in lines if line[3] is None and line[2]}
    items_by_id: dict[int, Item] = {}
    items_by_name: dict[str, Item] = {}
    if item_ids or item_names:
        for item in db.query(Item).filter(or_(Item.id.in_(item_ids), Item.name.in_(item_names))):
            items_by_id[item.id] = item
            items_by_name.setdefault(item.name.lower(), item)

    def resolve(txn_id: int, account_id: int | None, category: str | None, item_id: int | None) -> int | None:
        if account_id is not None and account_id in by_id:
            return account_id if account_id in pnl_ids else None
        name = (category or "").strip().lower()
        named = lookup.get(name) if name else None
        if named is not None:
            return named if named in pnl_ids else None
        item = items_by_id.get(item_id) if item_id is not None else items_by_name.get(name)
        if item is None:
            return None
        if txn_types.get(txn_id) in _SALES_TXN_TYPES:
            candidates = (item.income_account_id, item.expense_account_id)
        else:
            candidates = (item.expense_account_id, item.income_account_id)
        return next((c for c in candidates if c in pnl_ids), None)

    out: dict[int, list[tuple[int, float]]] = {}
    for txn_id, account_id, category, item_id, amount in lines:
        target = resolve(txn_id, account_id, category, item_id)
        if target is not None and amount:
            out.setdefault(txn_id, []).append((target, amount))
    return out


JOURNAL_TXN_TYPE = "Journal"


def row_postings(
    raw: float,
    resolved_id: int | None,
    register_account_id: int | None,
    transaction_id: int | None,
    txn_type: str | None,
    distributions: dict[int, list[tuple[int, float]]],
    expanded: set[int],
) -> list[tuple[int, float]]:
    """
    (P&L-side account, signed amount) pairs for one register row's `raw` amount.

    A transaction is expanded through its lines once, however many of its rows
    are splits: a journal writes one row per balance-sheet line, and each would
    otherwise repeat every income and expense line. Journal lines are already
    debit-positive, the sign `raw` uses, so they post as they are.
    """
    is_journal = txn_type == JOURNAL_TXN_TYPE and transaction_id in distributions
    if not is_journal and not needs_line_split(resolved_id, register_account_id):
        return [(resolved_id, raw)] if resolved_id is not None else []
    if transaction_id is None or transaction_id in expanded:
        return []
    expanded.add(transaction_id)
    parts = distributions.get(transaction_id, [])
    sign = 1.0 if is_journal or raw >= 0 else -1.0
    return [(account_id, sign * amount) for account_id, amount in parts]


def add_into(target: ColumnMap, source: ColumnMap) -> None:
    """Accumulate `source` into `target`, column by column."""
    for key, value in source.items():
        target[key] = target.get(key, 0.0) + value


def subtract_maps(left: ColumnMap, right: ColumnMap) -> ColumnMap:
    """`left - right` over the union of their columns, plus the grand total."""
    keys = set(left) | set(right) | {TOTAL_KEY}
    return {k: round(left.get(k, 0.0) - right.get(k, 0.0), 2) for k in keys}


def add_maps(left: ColumnMap, right: ColumnMap) -> ColumnMap:
    """`left + right` over the union of their columns, plus the grand total."""
    keys = set(left) | set(right) | {TOTAL_KEY}
    return {k: round(left.get(k, 0.0) + right.get(k, 0.0), 2) for k in keys}


def _rounded(source: ColumnMap, sign: int) -> ColumnMap:
    """Sign-corrected, 2dp copy of `source`, always carrying the grand total."""
    out = {k: round(sign * v, 2) for k, v in source.items()}
    out.setdefault(TOTAL_KEY, 0.0)
    return out


def _is_zero(amounts: ColumnMap) -> bool:
    return all(value == 0 for value in amounts.values())


def _amounts_by_account(
    db: Session,
    company_id: int,
    from_date: str,
    to_date: str,
    cash_basis: bool,
    accounts: list[Account],
    resolve_column: ColumnResolver,
) -> dict[int, ColumnMap]:
    """
    Sum register activity per account and per column for the period.

    Register rows carry the distribution account as a name (sometimes a colon
    path), so amounts are resolved by name. Payments are positive and deposits
    negative; income sections flip the sign later. Every row also lands in
    `TOTAL_KEY` so the grand total column stays independent of the grouping.
    """
    lookup = _name_lookup(accounts)
    register_types = {a.id: a.account_type for a in accounts}
    schedule = RecognitionSchedule(db, company_id, cash_basis)

    query = db.query(
        RegisterTransaction.account_name,
        RegisterTransaction.payment,
        RegisterTransaction.deposit,
        RegisterTransaction.transaction_id,
        RegisterTransaction.txn_date,
        RegisterTransaction.account_id,
        RegisterTransaction.txn_type,
    ).filter(RegisterTransaction.company_id == company_id)

    if not schedule.needs_full_scan:
        query = query.filter(
            RegisterTransaction.txn_date >= from_date,
            RegisterTransaction.txn_date <= to_date,
        )

    rows = query.all()
    resolved = [lookup.get((row[0] or "").lower()) for row in rows]
    split_txn_ids = {
        row[3]
        for row, account_id in zip(rows, resolved, strict=True)
        if row[3] is not None
        and (row[6] == JOURNAL_TXN_TYPE or needs_line_split(account_id, row[5]))
    }
    distributions = line_distributions(db, split_txn_ids, accounts, lookup)
    expanded: set[int] = set()

    totals: dict[int, ColumnMap] = {}
    for (
        (_name, payment, deposit, transaction_id, txn_date, register_account_id, txn_type),
        resolved_id,
    ) in zip(rows, resolved, strict=True):
        raw = (payment or 0.0) - (deposit or 0.0)
        if register_types.get(register_account_id) in CREDIT_REGISTER_TYPES:
            # Liability registers record the expense as a balance increase.
            raw = -raw
        postings = row_postings(
            raw, resolved_id, register_account_id, transaction_id, txn_type, distributions, expanded
        )
        if not postings:
            continue

        for recognised_on, fraction in schedule.events(txn_date, transaction_id):
            if recognised_on < from_date or recognised_on > to_date:
                continue
            column_key = resolve_column(recognised_on, transaction_id)
            for account_id, posted in postings:
                amount = posted * fraction
                bucket = totals.setdefault(account_id, {})
                bucket[TOTAL_KEY] = bucket.get(TOTAL_KEY, 0.0) + amount
                if column_key != TOTAL_KEY:
                    bucket[column_key] = bucket.get(column_key, 0.0) + amount

    return totals


def _build_node(
    account: Account,
    siblings: list[Account],
    amounts: dict[int, ColumnMap],
    sign: int,
) -> PnlAccountNode | None:
    """Build one account row and its subtree, or None when it has no activity."""
    children, children_totals = _build_nodes(siblings, amounts, account.id, sign)
    own = _rounded(amounts.get(account.id, {}), sign)
    totals = add_maps(own, children_totals)

    # Skip branches with no activity so the report stays readable.
    if not children and _is_zero(totals):
        return None

    return PnlAccountNode(
        id=account.id,
        name=account.display_name or account.name,
        amounts=own,
        totals=totals,
        children=children,
    )


def _build_nodes(
    accounts: list[Account],
    amounts: dict[int, ColumnMap],
    parent_id: int | None,
    sign: int,
) -> tuple[list[PnlAccountNode], ColumnMap]:
    """Build the account tree under `parent_id`, returning nodes and their totals."""
    nodes: list[PnlAccountNode] = []
    running: ColumnMap = {TOTAL_KEY: 0.0}

    siblings = [a for a in accounts if a.parent_id == parent_id]
    siblings.sort(key=lambda a: (a.display_name or a.name).lower())

    for account in siblings:
        node = _build_node(account, accounts, amounts, sign)
        if node is None:
            continue
        nodes.append(node)
        add_into(running, node.totals)

    return nodes, {k: round(v, 2) for k, v in running.items()}


def build_section(
    name: str,
    all_accounts: list[Account],
    amounts: dict[int, ColumnMap],
) -> PnlSection:
    """Build one P&L section from the accounts whose type belongs to it."""
    types = SECTION_TYPES[name]
    in_section = [a for a in all_accounts if a.account_type in types]
    section_ids = {a.id for a in in_section}
    sign = -1 if name in CREDIT_SECTIONS else 1

    # Treat accounts whose parent sits outside the section as section roots.
    roots = [a for a in in_section if a.parent_id not in section_ids]
    nodes: list[PnlAccountNode] = []
    totals: ColumnMap = {TOTAL_KEY: 0.0}
    for root in sorted(roots, key=lambda a: (a.display_name or a.name).lower()):
        node = _build_node(root, in_section, amounts, sign)
        if node is None:
            continue
        nodes.append(node)
        add_into(totals, node.totals)

    return PnlSection(
        name=name, rows=nodes, totals={k: round(v, 2) for k, v in totals.items()}
    )


def compute_sections(
    db: Session,
    company_id: int,
    from_date: str,
    to_date: str,
    accounting_method: str,
    display_columns_by: str = "Total",
) -> tuple[dict[str, PnlSection], list[PnlColumn]]:
    """
    Compute every P&L section for the period, plus the columns they span.

    Column labels are discovered while aggregating, so only columns with
    activity are returned.
    """
    accounts = (
        db.query(Account)
        .filter(Account.company_id == company_id, Account.is_active.is_(True))
        .all()
    )
    labels, resolve_column = build_column_resolver(
        db, company_id, display_columns_by, from_date, to_date
    )
    amounts = _amounts_by_account(
        db,
        company_id,
        from_date,
        to_date,
        cash_basis=accounting_method == "Cash",
        accounts=accounts,
        resolve_column=resolve_column,
    )
    sections = {name: build_section(name, accounts, amounts) for name in SECTION_TYPES}
    return sections, ordered_columns(labels, display_columns_by)


def income_and_expenses(
    db: Session,
    company_id: int,
    from_date: str = EPOCH,
    to_date: str = FOREVER,
    accounting_method: str = "Accrual",
) -> tuple[float, float]:
    """
    (income, expenses) for the window, read off the same ledger as the report.

    Every summary that quotes income, expenses or net income goes through here,
    so a figure on a dashboard can never disagree with the Profit and Loss
    report: a posted journal crediting an income account is revenue to both, or
    to neither. Deriving the same figures from `transactions.txn_type` instead
    is what let the two drift apart.
    """
    sections, _ = compute_sections(
        db, company_id, from_date, to_date, accounting_method, "Total"
    )

    def total(names: tuple[str, ...]) -> float:
        return round(sum(sections[n].totals.get(TOTAL_KEY, 0.0) for n in names), 2)

    return total(INCOME_SECTIONS), total(EXPENSE_SECTIONS)


def net_income(
    db: Session,
    company_id: int,
    from_date: str = EPOCH,
    to_date: str = FOREVER,
    accounting_method: str = "Accrual",
) -> float:
    """Net income for the window, tied to the Profit and Loss report."""
    income, expenses = income_and_expenses(
        db, company_id, from_date, to_date, accounting_method
    )
    return round(income - expenses, 2)
