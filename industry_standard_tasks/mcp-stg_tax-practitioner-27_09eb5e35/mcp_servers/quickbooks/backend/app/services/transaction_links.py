"""Links a transaction write makes beyond its own row.

The vendor a document belongs to, and the payable account a bill posts to.
"""

from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.transaction import Transaction
from app.models.vendor import Vendor

DEFAULT_COMPANY_ID = 1

_VENDOR_TXN_TYPES = {
    "Bill", "Bill Payment", "Vendor Credit", "Purchase Order",
    "Expense", "Cash Expense", "Credit Card Expense", "Credit Card Credit",
    "Check",
}
#: Documents that post against Accounts Payable rather than a bank or card.
_PAYABLE_TXN_TYPES = {"Bill", "Vendor Credit"}
_AP_ACCOUNT_TYPE = "Accounts payable (A/P)"


def link_vendor_and_payable(
    db: Session, txn_data: dict[str, object], previous: Transaction | None = None
) -> None:
    """Resolve ``vendor_id`` from ``payee_name`` and post A/P documents to A/P.

    Without a payable account a bill writes no register row at all, so it never
    reaches Accounts Payable or the P&L, and an edit of a seeded bill deleted the
    rows it did have.
    """
    txn_type = txn_data.get("txn_type")
    payee = txn_data.get("payee_name")
    if txn_type in _VENDOR_TXN_TYPES and payee and not txn_data.get("vendor_id"):
        if previous is not None and previous.vendor_id and previous.payee_name == payee:
            txn_data["vendor_id"] = previous.vendor_id
        else:
            vendor = (
                db.query(Vendor)
                .filter(Vendor.company_id == DEFAULT_COMPANY_ID, Vendor.display_name == payee)
                .first()
            )
            if vendor:
                txn_data["vendor_id"] = vendor.id
    if txn_type in _PAYABLE_TXN_TYPES and not txn_data.get("account_id"):
        payables = db.query(Account).filter(
            Account.company_id == DEFAULT_COMPANY_ID, Account.account_type == _AP_ACCOUNT_TYPE
        )
        # An edit keeps the payable it was on; only a new or unposted one takes the first.
        kept = (
            payables.filter(Account.id == previous.account_id).first()
            if previous is not None and previous.account_id is not None
            else None
        )
        ap_account = kept or payables.order_by(Account.id).first()
        if ap_account:
            txn_data["account_id"] = ap_account.id
