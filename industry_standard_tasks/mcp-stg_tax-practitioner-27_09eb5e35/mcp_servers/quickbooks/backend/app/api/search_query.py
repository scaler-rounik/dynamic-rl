"""Parser for the natural-language queries the search dropdown suggests.

The suggestion rows read like "credit card expense from squeaky kleen car wash
last 30 days" or "bill greater than or equal to $74.36 last 3 months". Treating
those as one literal string matches nothing, so they are decomposed into a
structured filter here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

# Longest first so "Bill Payment (Credit Card)" wins over "Bill".
KNOWN_TXN_TYPES: list[str] = [
    "Bill Payment (Credit Card)",
    "Billable Expense Charge",
    "Credit Card Expense",
    "Credit Card Charge",
    "Credit Card Credit",
    "Purchase Order",
    "Sales Receipt",
    "Item Receipt",
    "Bill Payment",
    "Cash Expense",
    "Credit Memo",
    "Sales Order",
    "Time Charge",
    "Estimate",
    "Expense",
    "Invoice",
    "Payment",
    "Journal",
    "Refund",
    "Charge",
    "Credit",
    "Check",
    "Bill",
]

_AMOUNT_RE = re.compile(
    r"(?:greater than or equal to|at least|over|more than)\s*\$?\s*([\d,]+(?:\.\d+)?)",
    re.IGNORECASE,
)
_LAST_DAYS_RE = re.compile(r"last\s+(\d+)\s+days?", re.IGNORECASE)
_LAST_MONTHS_RE = re.compile(r"last\s+(\d+)\s+months?", re.IGNORECASE)
_FROM_RE = re.compile(r"\bfrom\s+(.+?)(?=\s+last\s+\d+\s+(?:day|month)|$)", re.IGNORECASE)


@dataclass
class ParsedQuery:
    """Structured form of a search string. Empty fields mean "no constraint"."""

    raw: str
    txn_type: str | None = None
    payee: str | None = None
    min_amount: float | None = None
    since: date | None = None
    # Leftover words to match as free text when nothing structured was found.
    text_terms: list[str] = field(default_factory=list)

    @property
    def is_structured(self) -> bool:
        """
        A matched type alone is NOT structure: real QBO treats "bill" as free
        text and returns both Bill transactions and contacts named Bill, so a
        bare type word must fall through to the broad text search. Only a payee,
        amount or date constraint justifies narrowing.
        """
        return bool(self.payee) or self.min_amount is not None or self.since is not None


def parse_search_query(raw: str, today: date) -> ParsedQuery:
    """Decompose a suggestion-style query into filters."""
    text = raw.strip()
    parsed = ParsedQuery(raw=text)
    if not text:
        return parsed

    remainder = text

    amount_match = _AMOUNT_RE.search(remainder)
    if amount_match:
        try:
            parsed.min_amount = float(amount_match.group(1).replace(",", ""))
        except ValueError:
            parsed.min_amount = None
        remainder = remainder[: amount_match.start()] + remainder[amount_match.end() :]

    days_match = _LAST_DAYS_RE.search(remainder)
    months_match = _LAST_MONTHS_RE.search(remainder)
    if days_match:
        parsed.since = today - timedelta(days=int(days_match.group(1)))
        remainder = remainder[: days_match.start()] + remainder[days_match.end() :]
    elif months_match:
        # Approximate a month as 30 days; the seed data spans months, not day edges.
        parsed.since = today - timedelta(days=30 * int(months_match.group(1)))
        remainder = remainder[: months_match.start()] + remainder[months_match.end() :]

    from_match = _FROM_RE.search(remainder)
    if from_match:
        candidate = from_match.group(1).strip(" .,")
        if candidate:
            parsed.payee = candidate
        remainder = remainder[: from_match.start()] + remainder[from_match.end() :]

    lowered = remainder.lower()
    for known in KNOWN_TXN_TYPES:
        if known.lower() in lowered:
            parsed.txn_type = known
            index = lowered.index(known.lower())
            remainder = remainder[:index] + remainder[index + len(known) :]
            break

    leftovers = [
        word
        for word in re.split(r"\s+", remainder.strip())
        if word and word.lower() not in {"from", "and", "the", "last", "to", "of"}
    ]
    parsed.text_terms = leftovers
    return parsed
