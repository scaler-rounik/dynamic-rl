"""Global search schemas."""

from typing import Literal

from pydantic import BaseModel

BadgeStatus = Literal["paid", "overdue", "closed"]
JumpKind = Literal["link", "create"]
ContactKind = Literal["Customer", "Vendor"]


class TransactionHit(BaseModel):
    id: int
    # Recent-transaction label with the number attached, e.g. "Invoice 1022".
    label: str
    # Split parts: the query state renders these as separate cells
    # ("Invoice | 1027"), while recents use `label` ("Payment 1053").
    txn_type: str
    txn_number: str | None
    name: str | None
    date: str
    amount: float
    memo: str | None
    # Only set for types where a lifecycle state is meaningful to the user
    # (Invoice, Bill, Estimate) — an Expense or Payment row shows none.
    badge: BadgeStatus | None
    href: str


class SearchSuggestion(BaseModel):
    text: str


class SearchSuggestionsResponse(BaseModel):
    """Empty/focused state of the search dropdown."""

    placeholder: str
    suggestions: list[SearchSuggestion]
    recent_transactions: list[TransactionHit]


class JumpToItem(BaseModel):
    label: str
    href: str
    kind: JumpKind


class ContactHit(BaseModel):
    id: int
    kind: ContactKind
    display_name: str
    contact_name: str | None
    email: str | None
    href: str


class ReportHit(BaseModel):
    label: str
    href: str


class SearchResponse(BaseModel):
    """Query state of the search dropdown."""

    query: str
    jump_to: list[JumpToItem]
    # Total matches before truncation, so the UI can offer "Show N more".
    jump_to_total: int
    transactions: list[TransactionHit]
    contacts: list[ContactHit]
    reports: list[ReportHit]
