"""Column grouping for the Profit and Loss report ("Display columns by")."""

from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.transaction import Transaction
from app.models.vendor import Vendor
from app.schemas.report import PnlColumn

#: Reserved key for the always-present grand total column.
TOTAL_KEY = "__total__"

#: Options offered by the dropdown, in QBO's order.
DISPLAY_OPTIONS = (
    "Total",
    "Customer",
    "Employee",
    "Product/Service",
    "Days",
    "Weeks",
    "Months",
    "Quarters",
    "Years",
    "Vendor",
)

#: Groupings derived from the transaction date.
TIME_OPTIONS = frozenset({"Days", "Weeks", "Months", "Quarters", "Years"})

#: Column shown when a row can't be attributed to a group value.
UNSPECIFIED_KEY = "unspecified"
UNSPECIFIED_LABEL = "Not specified"

#: Maps a register row's (txn_date, transaction_id) to its column key.
ColumnResolver = Callable[[str, int | None], str]


def _week_bounds(day: datetime) -> tuple[datetime, datetime]:
    """Sunday-start week containing `day`."""
    start = day - timedelta(days=(day.weekday() + 1) % 7)
    return start, start + timedelta(days=6)


def _week_label(start: datetime, end: datetime, window: tuple[str, str]) -> str:
    """Week label clamped to the report window, as QBO does ("Jun 29-30 2026")."""
    lo, hi = start, end
    try:
        lo = max(start, datetime.strptime(window[0], "%Y-%m-%d"))
        hi = min(end, datetime.strptime(window[1], "%Y-%m-%d"))
    except ValueError:
        lo, hi = start, end
    if lo > hi:
        lo, hi = start, end
    if lo.month == hi.month:
        return f"{lo.strftime('%b')} {lo.day}-{hi.day} {hi.year}"
    return f"{lo.strftime('%b')} {lo.day} - {hi.strftime('%b')} {hi.day} {hi.year}"


def _time_bucket(
    txn_date: str, option: str, window: tuple[str, str]
) -> tuple[str, str] | None:
    """Column key and label for a date under a time-based grouping."""
    try:
        day = datetime.strptime(txn_date, "%Y-%m-%d")
    except ValueError:
        return None

    if option == "Days":
        return txn_date, day.strftime("%m/%d/%Y")

    if option == "Weeks":
        start, end = _week_bounds(day)
        return start.strftime("%Y-%m-%d"), _week_label(start, end, window)

    if option == "Months":
        return day.strftime("%Y-%m"), day.strftime("%b %Y")

    if option == "Quarters":
        quarter = (day.month - 1) // 3 + 1
        return f"{day.year}-Q{quarter}", f"Q{quarter} {day.year}"

    if option == "Years":
        return str(day.year), str(day.year)

    return None


def _party_names(db: Session, company_id: int, option: str) -> dict[int, tuple[str, str]]:
    """Map each transaction id to the (column key, label) of its customer/vendor."""
    if option == "Customer":
        rows = (
            db.query(Transaction.id, Customer.id, Customer.display_name)
            .join(Customer, Customer.id == Transaction.customer_id)
            .filter(Transaction.company_id == company_id)
            .all()
        )
    else:
        rows = (
            db.query(Transaction.id, Vendor.id, Vendor.display_name)
            .join(Vendor, Vendor.id == Transaction.vendor_id)
            .filter(Transaction.company_id == company_id)
            .all()
        )

    prefix = option.lower()
    by_txn: dict[int, tuple[str, str]] = {}
    for txn_id, party_id, name in rows:
        if name:
            # Key off the id so same-named parties stay in separate columns.
            by_txn[txn_id] = (f"{prefix}:{party_id}", name)
    return by_txn


def build_column_resolver(
    db: Session,
    company_id: int,
    option: str,
    window_start: str,
    window_end: str,
) -> tuple[dict[str, str], ColumnResolver]:
    """
    Return (labels-by-key, resolver).

    The resolver maps a register row's (txn_date, transaction_id) to its column
    key. Labels accumulate as rows are resolved, so only columns with data
    appear.
    """
    labels: dict[str, str] = {}

    if option == "Total" or option not in DISPLAY_OPTIONS:

        def resolve_total(_txn_date: str, _txn_id: int | None) -> str:
            return TOTAL_KEY

        return labels, resolve_total

    if option in TIME_OPTIONS:
        window = (window_start, window_end)

        def resolve_time(txn_date: str, _txn_id: int | None) -> str:
            bucket = _time_bucket(txn_date, option, window)
            if bucket is None:
                labels[UNSPECIFIED_KEY] = UNSPECIFIED_LABEL
                return UNSPECIFIED_KEY
            key, label = bucket
            labels[key] = label
            return key

        return labels, resolve_time

    if option in {"Customer", "Vendor"}:
        by_txn = _party_names(db, company_id, option)

        def resolve_party(_txn_date: str, txn_id: int | None) -> str:
            entry = by_txn.get(txn_id) if txn_id is not None else None
            if entry is None:
                labels[UNSPECIFIED_KEY] = UNSPECIFIED_LABEL
                return UNSPECIFIED_KEY
            key, label = entry
            labels[key] = label
            return key

        return labels, resolve_party

    # Employee and Product/Service have no link on register rows, so everything
    # lands in a single "Not specified" column.
    def resolve_unspecified(_txn_date: str, _txn_id: int | None) -> str:
        labels[UNSPECIFIED_KEY] = UNSPECIFIED_LABEL
        return UNSPECIFIED_KEY

    return labels, resolve_unspecified


def ordered_columns(labels: dict[str, str], option: str) -> list[PnlColumn]:
    """Columns in display order: chronological for time, else alphabetical."""
    if option == "Total":
        return []

    keys = [k for k in labels if k != UNSPECIFIED_KEY]
    if option in TIME_OPTIONS:
        # Time keys are ISO-ish, so lexicographic order is chronological.
        keys.sort()
    else:
        keys.sort(key=lambda k: labels[k].lower())

    columns = [PnlColumn(key=k, label=labels[k]) for k in keys]
    if UNSPECIFIED_KEY in labels:
        columns.append(PnlColumn(key=UNSPECIFIED_KEY, label=UNSPECIFIED_LABEL))
    return columns
