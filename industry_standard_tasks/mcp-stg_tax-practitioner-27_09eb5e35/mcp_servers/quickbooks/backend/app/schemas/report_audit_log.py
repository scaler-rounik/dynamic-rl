"""Pydantic schemas for the Audit Log."""

from pydantic import BaseModel


class AuditLogEntry(BaseModel):
    """One change recorded against a record."""

    #: ISO timestamp the change happened, used for ordering and display.
    changed_at: str
    #: Date part of `changed_at`, used by the date filter.
    date: str
    user: str
    #: "Added" or "Edited" — the leading word of the event sentence.
    event_prefix: str
    #: Entity the event is about, rendered as a link, e.g. "Invoice".
    event_link: str
    #: Trailing clause, e.g. "to Amy's Bird Sanctuary". Empty when there is none.
    event_suffix: str = ""
    #: "Transactions" or "Lists".
    category: str
    transaction_id: int | None = None
    txn_type: str | None = None


class AuditLogResponse(BaseModel):
    """A page of audit events."""

    company_name: str
    #: Every user that appears in the log, for the User filter.
    users: list[str]
    #: Total matching the filter, before paging.
    total: int
    #: 1-based index of the first and last entry returned.
    first: int
    last: int
    entries: list[AuditLogEntry]


class AuditSearchHit(BaseModel):
    """One typeahead suggestion, printed as its parts joined by pipes."""

    #: "transaction" or "contact".
    kind: str
    parts: list[str]
    transaction_id: int | None = None
    txn_type: str | None = None
    name: str | None = None


class AuditSearchResults(BaseModel):
    """Suggestions grouped the way QBO groups them."""

    transactions: list[AuditSearchHit] = []
    contacts: list[AuditSearchHit] = []
