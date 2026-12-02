"""Global search API routes (top-nav search bar)."""

from fastapi import APIRouter, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.api.search_catalog import JUMP_TO_CATALOG, REPORT_CATALOG
from app.api.search_query import parse_search_query
from app.clock import today as clock_today
from app.models.customer import Customer
from app.models.transaction import Transaction
from app.models.vendor import Vendor
from app.schemas.search import (
    BadgeStatus,
    ContactHit,
    JumpToItem,
    ReportHit,
    SearchResponse,
    SearchSuggestion,
    SearchSuggestionsResponse,
    TransactionHit,
)

router = APIRouter(prefix="/search", tags=["search"])

DEFAULT_COMPANY_ID = 1
RECENT_LIMIT = 14
JUMP_TO_LIMIT = 5
TRANSACTION_LIMIT = 6
CONTACT_LIMIT = 5
REPORT_LIMIT = 5

# A lifecycle badge is only meaningful for these types, so only they get one —
# matches QBO, where an Expense, Payment or Bill Payment row shows none even
# though those rows also carry a status value.
BADGED_TYPES = {"Invoice", "Bill", "Estimate"}

# Forms that load an existing record, as (path, query param). The param name
# differs per form — sales orders read ?orderId=, inventory docs read ?id=,
# everything else reads ?txnId= — so it is declared rather than assumed.
TXN_EDIT_HREFS: dict[str, tuple[str, str]] = {
    "Invoice": ("/app/invoice", "txnId"),
    "Bill": ("/expenses-bills/bill", "txnId"),
    "Bill Payment": ("/app/billpayment", "txnId"),
    "Bill Payment (Credit Card)": ("/app/billpayment", "txnId"),
    "Expense": ("/expenses-bills/expense", "txnId"),
    "Cash Expense": ("/expenses-bills/expense", "txnId"),
    "Credit Card Expense": ("/expenses-bills/expense", "txnId"),
    "Credit Card Charge": ("/expenses-bills/expense", "txnId"),
    "Credit Card Credit": ("/app/creditcardcredit", "txnId"),
    "Check": ("/app/check", "txnId"),
    "Estimate": ("/app/estimate", "txnId"),
    "Sales Receipt": ("/app/salesreceipt", "txnId"),
    "Sales Order": ("/app/commerce/orders/new", "orderId"),
    "Purchase Order": ("/app/purchaseorder", "id"),
    "Item Receipt": ("/app/itemreceipt", "id"),
    "Credit Memo": ("/app/creditmemo", "txnId"),
    "Refund": ("/app/refundreceipt", "txnId"),
    "Payment": ("/app/recvpayment", "txnId"),
}

# Types with no edit-by-id form in this app yet. Linking these to a create form
# would open a blank page, so they go to the list that actually shows the record.
TXN_LIST_HREFS: dict[str, str] = {
    # saleType values match TXN_TYPE_OPTIONS in the sales filter bar.
    "Journal": "/accounting/register",
    "Billable Expense Charge": "/expenses",
    "Charge": "/expenses",
    "Time Charge": "/app/timeactivity",
}


def _display_date(iso_date: str | None) -> str:
    """2026-06-11 -> 06/11/2026. Passes through anything unexpected."""
    if not iso_date:
        return ""
    parts = iso_date.split("-")
    if len(parts) != 3:
        return iso_date
    year, month, day = parts
    return f"{month}/{day}/{year}"


def _badge(txn: Transaction) -> BadgeStatus | None:
    if txn.txn_type not in BADGED_TYPES:
        return None
    status = (txn.status or "").strip().lower()
    if status.startswith("overdue"):
        return "overdue"
    if status == "paid":
        return "paid"
    if status == "closed":
        return "closed"
    return None


def _txn_name(txn: Transaction) -> str | None:
    if txn.payee_name:
        return txn.payee_name
    if txn.customer is not None:
        return str(txn.customer.display_name)
    if txn.vendor is not None:
        return str(txn.vendor.display_name)
    return None


def _txn_label(txn: Transaction) -> str:
    if txn.txn_number:
        return f"{txn.txn_type} {txn.txn_number}"
    return txn.txn_type


def _txn_href(txn: Transaction) -> str:
    """Prefer the edit form; fall back to a list that can show the record."""
    edit = TXN_EDIT_HREFS.get(txn.txn_type)
    if edit:
        base, param = edit
        separator = "&" if "?" in base else "?"
        return f"{base}{separator}{param}={txn.id}"
    # /app/sales is the real sales-transactions page; /sales/all is a stub.
    return TXN_LIST_HREFS.get(txn.txn_type, "/app/sales")


def _to_hit(txn: Transaction) -> TransactionHit:
    return TransactionHit(
        id=txn.id,
        label=_txn_label(txn),
        txn_type=txn.txn_type,
        txn_number=txn.txn_number,
        name=_txn_name(txn),
        date=_display_date(txn.txn_date),
        amount=txn.total or 0.0,
        memo=txn.memo,
        badge=_badge(txn),
        href=_txn_href(txn),
    )


def _build_suggestions(recent: list[Transaction]) -> list[SearchSuggestion]:
    """Natural-language suggestions derived from the newest real transactions."""
    named = [t for t in recent if _txn_name(t)]
    with_amount = [t for t in recent if (t.total or 0) > 0]
    suggestions: list[str] = []

    if named:
        first = named[0]
        suggestions.append(
            f"{first.txn_type.lower()} from {(_txn_name(first) or '').lower()} last 30 days"
        )
    if with_amount:
        second = with_amount[1] if len(with_amount) > 1 else with_amount[0]
        suggestions.append(
            f"{second.txn_type.lower()} greater than or equal to ${second.total:,.2f} last 3 months"
        )
    if len(with_amount) > 2:
        third = with_amount[2]
        suggestions.append(
            f"{third.txn_type.lower()} greater than or equal to ${third.total:,.2f}"
        )

    # De-duplicate while preserving order.
    unique = list(dict.fromkeys(suggestions))
    return [SearchSuggestion(text=text) for text in unique]


def _search_transactions(db: Session, term: str) -> list[Transaction]:
    """Match transactions, understanding the suggestion-style NL queries.

    "credit card expense from squeaky kleen car wash last 30 days" becomes a
    type + payee + date filter rather than one literal LIKE that matches nothing.
    """
    parsed = parse_search_query(term, clock_today())
    query = db.query(Transaction).filter(Transaction.company_id == DEFAULT_COMPANY_ID)

    if parsed.is_structured:
        if parsed.txn_type:
            query = query.filter(Transaction.txn_type.ilike(f"%{parsed.txn_type}%"))
        if parsed.payee:
            payee_like = f"%{parsed.payee}%"
            query = query.filter(
                or_(
                    Transaction.payee_name.ilike(payee_like),
                    Transaction.customer.has(Customer.display_name.ilike(payee_like)),
                    Transaction.vendor.has(Vendor.display_name.ilike(payee_like)),
                )
            )
        if parsed.min_amount is not None:
            query = query.filter(Transaction.total >= parsed.min_amount)
        if parsed.since is not None:
            query = query.filter(Transaction.txn_date >= parsed.since.isoformat())
    else:
        like = f"%{term}%"
        query = query.filter(
            or_(
                Transaction.txn_type.ilike(like),
                Transaction.txn_number.ilike(like),
                Transaction.payee_name.ilike(like),
                Transaction.memo.ilike(like),
                Transaction.category.ilike(like),
            )
        )

    return (
        query.order_by(Transaction.txn_date.desc(), Transaction.id.desc())
        .limit(TRANSACTION_LIMIT)
        .all()
    )


@router.get("/suggestions", response_model=SearchSuggestionsResponse)
def get_search_suggestions(db: Session = DbSession) -> SearchSuggestionsResponse:
    """Focused-but-empty state: dynamic placeholder, suggestions, recents."""
    recent = (
        db.query(Transaction)
        .filter(Transaction.company_id == DEFAULT_COMPANY_ID)
        .order_by(Transaction.txn_date.desc(), Transaction.id.desc())
        .limit(RECENT_LIMIT)
        .all()
    )
    suggestions = _build_suggestions(recent)
    placeholder = (
        f'Try searching for "{suggestions[0].text}"'
        if suggestions
        else "Navigate. Find transactions, contacts, help, reports, and more."
    )
    return SearchSuggestionsResponse(
        placeholder=placeholder,
        suggestions=suggestions,
        recent_transactions=[_to_hit(t) for t in recent],
    )


@router.get("", response_model=SearchResponse)
def global_search(
    db: Session = DbSession,
    q: str = Query(default="", description="Free-text query"),
) -> SearchResponse:
    """Query state: jump-to destinations, transactions, contacts and reports."""
    term = q.strip()
    if not term:
        return SearchResponse(
            query="", jump_to=[], jump_to_total=0, transactions=[], contacts=[], reports=[]
        )

    needle = term.lower()
    like = f"%{term}%"

    jump_matches = [
        JumpToItem(label=label, href=href, kind=kind)
        for label, href, kind in JUMP_TO_CATALOG
        if needle in label.lower()
    ]

    report_matches = [
        ReportHit(label=label, href=href)
        for label, href in REPORT_CATALOG
        if needle in label.lower()
    ]

    txns = _search_transactions(db, term)

    customers = (
        db.query(Customer)
        .filter(
            Customer.company_id == DEFAULT_COMPANY_ID,
            or_(
                Customer.display_name.ilike(like),
                Customer.company_name.ilike(like),
                Customer.email.ilike(like),
                Customer.first_name.ilike(like),
                Customer.last_name.ilike(like),
            ),
        )
        .order_by(Customer.display_name)
        .limit(CONTACT_LIMIT)
        .all()
    )

    vendors = (
        db.query(Vendor)
        .filter(
            Vendor.company_id == DEFAULT_COMPANY_ID,
            or_(
                Vendor.display_name.ilike(like),
                Vendor.company_name.ilike(like),
                Vendor.email.ilike(like),
            ),
        )
        .order_by(Vendor.display_name)
        .limit(CONTACT_LIMIT)
        .all()
    )

    contacts: list[ContactHit] = [
        ContactHit(
            id=c.id,
            kind="Customer",
            display_name=c.display_name,
            contact_name=" ".join(p for p in (c.first_name, c.last_name) if p) or None,
            email=c.email,
            href=f"/app/customerdetail?nameId={c.id}",
        )
        for c in customers
    ] + [
        ContactHit(
            id=v.id,
            kind="Vendor",
            display_name=v.display_name,
            contact_name=" ".join(p for p in (v.first_name, v.last_name) if p) or None,
            email=v.email,
            href=f"/app/vendordetail?nameId={v.id}",
        )
        for v in vendors
    ]

    return SearchResponse(
        query=term,
        jump_to=jump_matches[:JUMP_TO_LIMIT],
        jump_to_total=len(jump_matches),
        transactions=[_to_hit(t) for t in txns],
        contacts=contacts[:CONTACT_LIMIT],
        reports=report_matches[:REPORT_LIMIT],
    )
