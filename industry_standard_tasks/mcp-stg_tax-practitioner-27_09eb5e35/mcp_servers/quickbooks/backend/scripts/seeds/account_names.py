"""Resolution of distribution-account names used by register/ledger rows.

Register rows (and transaction line categories) carry the distribution account
as a *name* rather than a foreign key — sometimes a plain name ("Utilities"),
sometimes a colon path ("Automobile:Fuel"). The Profit & Loss report resolves
those names back to accounts, so a name that matches nothing is silently
dropped from the report.

This module mirrors the report's name-resolution rules and adds the fallbacks
needed to keep the seeded reference data resolvable.
"""

from __future__ import annotations

from app.models.account import Account
from sqlalchemy.orm import Session

#: Markers used by the reference data when a transaction has several
#: distribution accounts. These have no single account to post against.
SPLIT_MARKERS = frozenset({"-split-", "--split--", "split", "-splits-"})

#: Names that appear in the reference register/ledger data but do not exist in
#: the reference chart of accounts. Each maps to the closest account that does.
#:
#: "Office Supplies" is QuickBooks' colloquial label; the sample company's
#: chart of accounts calls it "Office Expenses" (and has no "Office Supplies"
#: account), so the rows are re-pointed rather than inventing an account that
#: the reference Chart of Accounts page does not list.
#:
#: "Job Materials" on its own collides with the *income* account of the same
#: name; every reference row using it is a vendor bill, so it resolves to the
#: expense side.
ACCOUNT_NAME_ALIASES: dict[str, str] = {
    "office supplies": "Office Expenses",
    "shipping and delivery expense": "Office Expenses",
    "job materials": "Job Expenses:Job Materials",
}


class AccountNameIndex:
    """Resolves account names the same way the Profit & Loss report does."""

    def __init__(self, accounts: list[Account]) -> None:
        self._by_id: dict[int, Account] = {a.id: a for a in accounts}
        self._full_path: dict[int, str] = {
            a.id: self._build_full_path(a) for a in accounts
        }
        lookup: dict[str, Account] = {}
        # Plain names first so full paths win on collision — same precedence as
        # the report's own lookup.
        for account in accounts:
            lookup.setdefault((account.display_name or account.name).lower(), account)
        for account in accounts:
            lookup[self._full_path[account.id].lower()] = account
        self._lookup = lookup

    def _build_full_path(self, account: Account) -> str:
        parts: list[str] = []
        current: Account | None = account
        depth = 0
        while current is not None and depth < 10:
            parts.insert(0, current.display_name or current.name)
            current = self._by_id.get(current.parent_id) if current.parent_id else None
            depth += 1
        return ":".join(parts)

    def full_path(self, account: Account) -> str:
        """Canonical colon path for `account` (what the report matches on)."""
        return self._full_path.get(account.id, account.display_name or account.name)

    def match(self, name: str) -> Account | None:
        """Exact lookup, with no fallbacks."""
        return self._lookup.get(name.strip().lower())

    def resolve(self, raw: str | None) -> Account | None:
        """Best-effort account for a register/ledger category string.

        Tries the name as given, then the alias table, then progressively
        shorter colon paths (a missing sub-account falls back to its parent),
        then the trailing segment on its own.
        """
        if not raw:
            return None
        name = raw.strip()
        if not name or name.lower() in SPLIT_MARKERS:
            return None

        # Aliases win over a direct hit: they exist precisely because the name
        # either matches nothing or matches the wrong side of the ledger.
        aliased = ACCOUNT_NAME_ALIASES.get(name.lower())
        if aliased:
            name = aliased

        direct = self.match(name)
        if direct is not None:
            return direct

        segments = name.split(":")
        for cut in range(len(segments) - 1, 0, -1):
            candidate = self.match(":".join(segments[:cut]))
            if candidate is not None:
                return candidate
        if len(segments) > 1:
            return self.match(segments[-1])
        return None


def build_account_name_index(db: Session, company_id: int) -> AccountNameIndex:
    """Build an index over the company's active accounts."""
    accounts = (
        db.query(Account)
        .filter(Account.company_id == company_id, Account.is_active.is_(True))
        .order_by(Account.id)
        .all()
    )
    return AccountNameIndex(accounts)
