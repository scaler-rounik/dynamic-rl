"""Balance Sheet computation.

Balances come from `register_transactions` rather than the static
`accounts.balance` column: a Balance Sheet is a point-in-time view, and only the
registers can be cut off at an "as of" date. The two agree exactly — for every
account, `accounts.balance == sum(deposit) - sum(payment)` over its own register
— so an as-of date at or past the last transaction reproduces the Chart of
Accounts figures the rest of the app shows.

The same `sum(deposit) - sum(payment)` convention is used for every account
type: it yields a debit-positive figure for assets and a credit-positive figure
for liabilities and equity, which is how QBO presents them.
"""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.register_transaction import RegisterTransaction
from app.schemas.report_balance import BalanceNode, ReportColumn
from app.services.pnl_recognition import RecognitionSchedule
from app.services.profit_and_loss import EPOCH, add_into
from app.services.profit_and_loss import net_income as ledger_net_income

#: Amounts keyed by column key.
ColumnMap = dict[str, float]

#: Column key of the "as of" column on the single-column reports.
AS_OF_KEY = "as_of"
#: Column keys used by the Comparison report.
PRIOR_KEY = "prior"
CHANGE_KEY = "change"
PCT_CHANGE_KEY = "pct_change"


@dataclass(frozen=True)
class GroupSpec:
    """One node of the fixed Balance Sheet outline.

    A spec either names the account types it collects (`types`) or nests further
    specs (`children`) — never both.
    """

    name: str
    total_label: str
    types: tuple[str, ...] = ()
    children: tuple["GroupSpec", ...] = field(default_factory=tuple)


BANK = "Bank"
RECEIVABLE = "Accounts receivable (A/R)"
OTHER_CURRENT_ASSETS = "Other Current Assets"
FIXED_ASSETS = "Fixed Assets"
OTHER_ASSETS = "Other Assets"
PAYABLE = "Accounts payable (A/P)"
CREDIT_CARD = "Credit Card"
OTHER_CURRENT_LIABILITIES = "Other Current Liabilities"
LONG_TERM_LIABILITIES = "Long Term Liabilities"
EQUITY = "Equity"

ASSETS_SPEC = GroupSpec(
    name="Assets",
    total_label="Total for Assets",
    children=(
        GroupSpec(
            name="Current Assets",
            total_label="Total for Current Assets",
            children=(
                GroupSpec("Bank Accounts", "Total for Bank Accounts", types=(BANK,)),
                GroupSpec(
                    "Accounts Receivable",
                    "Total for Accounts Receivable",
                    types=(RECEIVABLE,),
                ),
                GroupSpec(
                    "Other Current Assets",
                    "Total for Other Current Assets",
                    types=(OTHER_CURRENT_ASSETS,),
                ),
            ),
        ),
        GroupSpec("Fixed Assets", "Total for Fixed Assets", types=(FIXED_ASSETS,)),
        # QBO hangs Other Assets off Assets directly, beside Current and Fixed —
        # it is neither current nor depreciable.
        GroupSpec("Other Assets", "Total for Other Assets", types=(OTHER_ASSETS,)),
    ),
)

LIABILITIES_SPEC = GroupSpec(
    name="Liabilities and Equity",
    total_label="Total for Liabilities and Equity",
    children=(
        GroupSpec(
            name="Liabilities",
            total_label="Total for Liabilities",
            children=(
                GroupSpec(
                    name="Current Liabilities",
                    total_label="Total for Current Liabilities",
                    children=(
                        GroupSpec(
                            "Accounts Payable",
                            "Total for Accounts Payable",
                            types=(PAYABLE,),
                        ),
                        GroupSpec(
                            "Credit Cards", "Total for Credit Cards", types=(CREDIT_CARD,)
                        ),
                        GroupSpec(
                            "Other Current Liabilities",
                            "Total for Other Current Liabilities",
                            types=(OTHER_CURRENT_LIABILITIES,),
                        ),
                    ),
                ),
                GroupSpec(
                    "Long-term Liabilities",
                    "Total for Long-term Liabilities",
                    types=(LONG_TERM_LIABILITIES,),
                ),
            ),
        ),
        GroupSpec("Equity", "Total for Equity", types=(EQUITY,)),
    ),
)

#: Every account type the Balance Sheet knows about, in report order.
BALANCE_SHEET_TYPES: tuple[str, ...] = (
    BANK,
    RECEIVABLE,
    OTHER_CURRENT_ASSETS,
    FIXED_ASSETS,
    OTHER_ASSETS,
    PAYABLE,
    CREDIT_CARD,
    OTHER_CURRENT_LIABILITIES,
    LONG_TERM_LIABILITIES,
    EQUITY,
)

ACCRUAL = "Accrual"
CASH = "Cash"


def format_as_of(as_of: str) -> str:
    """"As of July 30, 2026"."""
    try:
        return f"As of {datetime.strptime(as_of, '%Y-%m-%d').strftime('%B %-d, %Y')}"
    except ValueError:
        return f"As of {as_of}"


def prior_year(as_of: str) -> str:
    """The same day one year earlier; Feb 29 falls back to Feb 28."""
    try:
        parsed = datetime.strptime(as_of, "%Y-%m-%d")
    except ValueError:
        return as_of
    try:
        return parsed.replace(year=parsed.year - 1).strftime("%Y-%m-%d")
    except ValueError:
        return parsed.replace(year=parsed.year - 1, day=28).strftime("%Y-%m-%d")


def balance_sheet_accounts(db: Session, company_id: int) -> list[Account]:
    """Active accounts that belong on the Balance Sheet."""
    return (
        db.query(Account)
        .filter(
            Account.company_id == company_id,
            Account.is_active.is_(True),
            Account.account_type.in_(BALANCE_SHEET_TYPES),
        )
        .all()
    )


def balances_as_of(
    db: Session,
    company_id: int,
    as_of: str,
    accounting_method: str = ACCRUAL,
) -> dict[int, float]:
    """
    Register-derived balance per account through `as_of`, inclusive.

    On a cash basis a row is carried at the fraction of its document that has
    actually been paid by `as_of`, using the same recognition schedule the P&L
    runs on. Both sides of an entry are scaled together, so an unpaid invoice
    drops out of Accounts Receivable and out of income alike, and the sheet
    stays as balanced as it was on an accrual basis.
    """
    if accounting_method != CASH:
        rows = (
            db.query(
                RegisterTransaction.account_id,
                func.sum(
                    func.coalesce(RegisterTransaction.deposit, 0.0)
                    - func.coalesce(RegisterTransaction.payment, 0.0)
                ),
            )
            .filter(
                RegisterTransaction.company_id == company_id,
                RegisterTransaction.txn_date <= as_of,
            )
            .group_by(RegisterTransaction.account_id)
            .all()
        )
        return {account_id: round(total or 0.0, 2) for account_id, total in rows}

    schedule = RecognitionSchedule(db, company_id, cash_basis=True)
    totals: dict[int, float] = {}
    # Cash basis recognises on payment dates, which can fall after a document's
    # own date, so rows cannot be pre-filtered by `txn_date`.
    for row in (
        db.query(RegisterTransaction)
        .filter(RegisterTransaction.company_id == company_id)
        .all()
    ):
        raw = (row.deposit or 0.0) - (row.payment or 0.0)
        if raw == 0:
            continue
        recognised = sum(
            fraction
            for when, fraction in schedule.events(row.txn_date, row.transaction_id)
            if when <= as_of
        )
        if recognised:
            totals[row.account_id] = totals.get(row.account_id, 0.0) + raw * recognised

    return {account_id: round(total, 2) for account_id, total in totals.items()}


def balances_by_column(
    db: Session,
    company_id: int,
    cutoffs: dict[str, str],
    accounting_method: str = ACCRUAL,
) -> dict[int, ColumnMap]:
    """Balance per account, per column key, each column cut off at its own date."""
    merged: dict[int, ColumnMap] = {}
    for key, cutoff in cutoffs.items():
        for account_id, value in balances_as_of(
            db, company_id, cutoff, accounting_method
        ).items():
            merged.setdefault(account_id, {})[key] = value
    return merged


def net_income_through(
    db: Session, company_id: int, as_of: str, accounting_method: str
) -> float:
    """Cumulative net income through `as_of`, on the same basis as the P&L report.

    Sourced from the shared P&L computation so the Balance Sheet's Net Income
    line ties to the Profit and Loss report, as it must in QBO.
    """
    return ledger_net_income(db, company_id, EPOCH, as_of, accounting_method)


def _is_zero(amounts: ColumnMap) -> bool:
    return all(value == 0 for value in amounts.values())


def _sum_maps(maps: list[ColumnMap], columns: list[str]) -> ColumnMap:
    running: ColumnMap = {key: 0.0 for key in columns}
    for source in maps:
        add_into(running, source)
    return {key: round(value, 2) for key, value in running.items()}


def _account_node(
    account: Account,
    siblings: list[Account],
    balances: dict[int, ColumnMap],
    columns: list[str],
    prefix: str,
) -> BalanceNode | None:
    """Build one account row and its sub-accounts, or None when all are empty."""
    children = _account_nodes(siblings, balances, account.id, columns, prefix)
    own = {key: balances.get(account.id, {}).get(key, 0.0) for key in columns}
    totals = _sum_maps([own] + [child.totals for child in children], columns)

    if not children and _is_zero(totals):
        return None

    name = account.display_name or account.name
    return BalanceNode(
        key=f"{prefix}:a{account.id}",
        name=name,
        level="account",
        amounts=own,
        totals=totals,
        children=children,
        total_label=f"Total {name}" if children else None,
    )


def _account_nodes(
    accounts: list[Account],
    balances: dict[int, ColumnMap],
    parent_id: int | None,
    columns: list[str],
    prefix: str,
) -> list[BalanceNode]:
    siblings = [a for a in accounts if a.parent_id == parent_id]
    siblings.sort(key=lambda a: (a.display_name or a.name).lower())
    nodes: list[BalanceNode] = []
    for account in siblings:
        node = _account_node(account, accounts, balances, columns, prefix)
        if node is not None:
            nodes.append(node)
    return nodes


def _group_node(
    spec: GroupSpec,
    accounts: list[Account],
    balances: dict[int, ColumnMap],
    columns: list[str],
    extra_rows: dict[str, ColumnMap],
    prefix: str = "",
) -> BalanceNode:
    """Build one outline node, recursing into sub-groups or account types.

    `extra_rows` injects computed lines that have no account behind them (the
    Equity section's Net Income), keyed by the group name they belong to.
    """
    key = f"{prefix}{spec.name}"
    children: list[BalanceNode] = []

    if spec.types:
        in_group = [a for a in accounts if a.account_type in spec.types]
        group_ids = {a.id for a in in_group}
        roots = [a for a in in_group if a.parent_id not in group_ids]
        roots.sort(key=lambda a: (a.display_name or a.name).lower())
        for root in roots:
            node = _account_node(root, in_group, balances, columns, key)
            if node is not None:
                children.append(node)
    else:
        for child_spec in spec.children:
            child = _group_node(
                child_spec, accounts, balances, columns, extra_rows, f"{key}/"
            )
            # Drop scaffolding that collected nothing, as QBO does.
            if child.children:
                children.append(child)

    injected = extra_rows.get(spec.name)
    if injected is not None:
        children.append(
            BalanceNode(
                key=f"{key}:net-income",
                name="Net Income",
                level="account",
                amounts=injected,
                totals=injected,
            )
        )

    return BalanceNode(
        key=key,
        name=spec.name,
        level="section" if prefix == "" else "group",
        totals=_sum_maps([child.totals for child in children], columns),
        children=children,
        total_label=spec.total_label,
    )


def strip_accounts(node: BalanceNode) -> BalanceNode:
    """Drop every account row, leaving the outline — the Summary report's shape."""
    kept = [strip_accounts(c) for c in node.children if c.level != "account"]
    return node.model_copy(update={"children": kept})


def _add_change_columns(node: BalanceNode) -> None:
    """Add $ and % change to a node's maps, in place, then recurse."""
    for amounts in (node.amounts, node.totals):
        if not amounts:
            continue
        current = amounts.get(AS_OF_KEY, 0.0)
        prior = amounts.get(PRIOR_KEY, 0.0)
        amounts[CHANGE_KEY] = round(current - prior, 2)
        # A percentage off a zero base is undefined; QBO leaves the cell blank.
        if prior:
            amounts[PCT_CHANGE_KEY] = round((current - prior) / abs(prior) * 100, 2)
    for child in node.children:
        _add_change_columns(child)


def build_tree(
    db: Session,
    company_id: int,
    cutoffs: dict[str, str],
    accounting_method: str,
) -> tuple[BalanceNode, BalanceNode]:
    """Build the ASSETS and LIABILITIES AND EQUITY trees over `cutoffs`' columns."""
    accounts = balance_sheet_accounts(db, company_id)
    balances = balances_by_column(db, company_id, cutoffs, accounting_method)
    columns = list(cutoffs)
    net_income = {
        key: net_income_through(db, company_id, cutoff, accounting_method)
        for key, cutoff in cutoffs.items()
    }
    assets = _group_node(ASSETS_SPEC, accounts, balances, columns, {})
    liabilities = _group_node(
        LIABILITIES_SPEC, accounts, balances, columns, {"Equity": net_income}
    )
    return assets, liabilities


def comparison_columns(as_of: str) -> tuple[dict[str, str], list[ReportColumn]]:
    """Cutoffs and column headers for the year-over-year Comparison report."""
    previous = prior_year(as_of)
    cutoffs = {AS_OF_KEY: as_of, PRIOR_KEY: previous}
    # QBO shows the two "as of" columns only — no $ / % change columns.
    columns = [
        ReportColumn(key=AS_OF_KEY, label=f"As of {_column_label(as_of)}"),
        ReportColumn(key=PRIOR_KEY, label=f"As of {_column_label(previous)} (PY)"),
    ]
    return cutoffs, columns


def _column_label(as_of: str) -> str:
    try:
        return datetime.strptime(as_of, "%Y-%m-%d").strftime("%b %-d, %Y")
    except ValueError:
        return as_of


def apply_change_columns(assets: BalanceNode, liabilities: BalanceNode) -> None:
    """Derive the Comparison report's change columns from its two date columns."""
    _add_change_columns(assets)
    _add_change_columns(liabilities)


def out_of_balance(
    assets: BalanceNode, liabilities: BalanceNode, columns: list[str]
) -> ColumnMap:
    """Total Assets minus Total Liabilities and Equity, per column."""
    return {
        key: round(assets.totals.get(key, 0.0) - liabilities.totals.get(key, 0.0), 2)
        for key in columns
    }
