"""Seeder for Invoice + InvoiceLine records with per-invoice line-item data.

Extracted from quickbooks_seed.py to keep files under 800 lines.
"""

from __future__ import annotations

from sqlalchemy.orm import Session


# ---------------------------------------------------------------------------
# Per-invoice line-item definitions
# (item_name, description, quantity, unit_price)
# Every set is hand-verified to sum to the invoice total.
# ---------------------------------------------------------------------------
_INVOICE_LINE_DATA: dict[str, list[tuple[str, str, float, float]]] = {
    # Amy's Bird Sanctuary - $108.00
    "1001": [
        ("Trimming",      "Tree and Shrub Trimming",  1.0, 35.00),
        ("Pest Control",  "Pest Control Services",    1.0, 35.00),
        ("Rocks",         "Garden Rocks",             1.0, 22.50),
        ("Soil",          "2 cubic ft. bag",          1.0, 15.50),
    ],
    # Cool Cars - $2,369.52
    "1004": [
        ("Rock Fountain", "Rock Fountain",                   8.0, 275.00),
        ("Design",        "Custom Design",                   1.0,  75.00),
        ("Rocks",         "Garden Rocks",                    4.0,  22.50),
        ("Soil",          "2 cubic ft. bag",                 1.0,   4.52),
    ],
    # Freeman Sporting Goods:55 Twin Lane - $54.00
    "1005": [
        ("Installation",  "Installation of landscape design", 1.0, 50.00),
        ("Soil",          "2 cubic ft. bag",                  1.0,  4.00),
    ],
    # Freeman Sporting Goods:55 Twin Lane - $86.40
    "1006": [
        ("Design",        "Custom Design",           1.0, 75.00),
        ("Trimming",      "Tree and Shrub Trimming", 1.0, 11.40),
    ],
    # John Melton - $750.00
    "1007": [
        ("Rock Fountain", "Rock Fountain",                   2.0, 275.00),
        ("Installation",  "Installation of landscape design", 4.0,  50.00),
    ],
    # Travis Waldron - $103.55
    "1009": [
        ("Rocks",    "Garden Rocks",         2.0, 22.50),
        ("Trimming", "Tree and Shrub Trimming", 1.0, 35.00),
        ("Sod",      "Sod",                  1.0, 15.00),
        ("Soil",     "2 cubic ft. bag",      1.0,  8.55),
    ],
    # Weiskopf Consulting - $375.00
    "1010": [
        ("Rock Fountain", "Rock Fountain",                   1.0, 275.00),
        ("Installation",  "Installation of landscape design", 2.0,  50.00),
    ],
    # Shara Barnett:Barnett Design - $274.50
    "1012": [
        ("Design",  "Custom Design",  3.0, 75.00),
        ("Rocks",   "Garden Rocks",   2.0, 22.50),
        ("Pump",    "Fountain Pump",  1.0,  4.50),
    ],
    # Travis Waldron - $81.00
    "1013": [
        ("Design",           "Custom Design",  1.0, 75.00),
        ("Sprinkler Pipes",  "Sprinkler Pipes", 1.0,  4.00),
        ("Sprinkler Heads",  "Sprinkler Heads", 1.0,  2.00),
    ],
    # Paulsen Medical Supplies - $954.75
    "1015": [
        ("Rock Fountain", "Rock Fountain",    3.0, 275.00),
        ("Design",        "Custom Design",    1.0,  75.00),
        ("Rocks",         "Garden Rocks",     2.0,  22.50),
        ("Soil",          "2 cubic ft. bag",  1.0,   9.75),
    ],
    # Kookies by Kathy - $75.00
    "1016": [
        ("Design", "Custom Design", 1.0, 75.00),
    ],
    # Sushi by Katsuyuki - $80.00
    "1017": [
        ("Pest Control", "Pest Control Services", 1.0, 35.00),
        ("Sod",          "Sod",                   3.0, 15.00),
    ],
    # Sushi by Katsuyuki - $80.00
    "1018": [
        ("Trimming", "Tree and Shrub Trimming", 1.0, 35.00),
        ("Sod",      "Sod",                     3.0, 15.00),
    ],
    # Sushi by Katsuyuki - $80.00
    "1019": [
        ("Sod",      "Sod",                   2.0, 15.00),
        ("Trimming", "Tree and Shrub Trimming", 1.0, 35.00),
        ("Pump",     "Fountain Pump",           1.0, 15.00),
    ],
    # Amy's Bird Sanctuary - $459.00
    "1021": [
        ("Rock Fountain", "Rock Fountain",                   1.0, 275.00),
        ("Installation",  "Installation of landscape design", 3.0,  50.00),
        ("Rocks",         "Garden Rocks",                    1.0,  22.50),
        ("Soil",          "2 cubic ft. bag",                 1.0,  11.50),
    ],
    # Jeff's Jalopies - $81.00
    "1022": [
        ("Design",           "Custom Design",   1.0, 75.00),
        ("Sprinkler Pipes",  "Sprinkler Pipes",  1.0,  4.00),
        ("Sprinkler Heads",  "Sprinkler Heads",  1.0,  2.00),
    ],
    # Red Rock Diner - $70.00
    "1023": [
        ("Trimming", "Tree and Shrub Trimming", 2.0, 35.00),
    ],
    # Amy's Bird Sanctuary - $205.00
    "1025": [
        ("Design",   "Custom Design",           2.0, 75.00),
        ("Trimming", "Tree and Shrub Trimming", 1.0, 35.00),
        ("Soil",     "2 cubic ft. bag",         2.0, 10.00),
    ],
    # Bill's Windsurf Shop - $85.00
    "1027": [
        ("Pest Control", "Pest Control Services",           1.0, 35.00),
        ("Installation", "Installation of landscape design", 1.0, 50.00),
    ],
    # Freeman Sporting Goods:55 Twin Lane - $81.00
    "1028": [
        ("Trimming", "Tree and Shrub Trimming", 1.0, 35.00),
        ("Sod",      "Sod",                     1.0, 15.00),
        ("Rocks",    "Garden Rocks",            1.0, 22.50),
        ("Soil",     "2 cubic ft. bag",         1.0,  8.50),
    ],
    # Dukes Basketball Camp - $460.40
    "1029": [
        ("Rock Fountain", "Rock Fountain",                   1.0, 275.00),
        ("Installation",  "Installation of landscape design", 3.0,  50.00),
        ("Rocks",         "Garden Rocks",                    1.0,  22.50),
        ("Soil",          "2 cubic ft. bag",                 1.0,  12.90),
    ],
    # Travis Waldron - $414.72
    "1032": [
        ("Rock Fountain", "Rock Fountain",           1.0, 275.00),
        ("Rocks",         "Garden Rocks",            2.0,  22.50),
        ("Trimming",      "Tree and Shrub Trimming", 2.0,  35.00),
        ("Soil",          "2 cubic ft. bag",         2.0,  10.00),
        ("Pump",          "Fountain Pump",            1.0,   4.72),
    ],
    # Geeta Kalapatapu - $629.10
    "1033": [
        ("Rock Fountain", "Rock Fountain",  2.0, 275.00),
        ("Rocks",         "Garden Rocks",   3.0,  22.50),
        ("Soil",          "2 cubic ft. bag", 1.0,  11.60),
    ],
    # Rondonuwu Fruit and Vegi - $78.60
    "1034": [
        ("Trimming",     "Tree and Shrub Trimming", 1.0, 35.00),
        ("Pest Control", "Pest Control Services",   1.0, 35.00),
        ("Soil",         "2 cubic ft. bag",         1.0,  8.60),
    ],
    # Mark Cho - $314.28
    "1035": [
        ("Rock Fountain", "Rock Fountain",  1.0, 275.00),
        ("Rocks",         "Garden Rocks",   1.0,  22.50),
        ("Soil",          "2 cubic ft. bag", 1.0,  16.78),
    ],
    # Freeman Sporting Goods:0969 Ocean View Road - $477.50
    "1036": [
        ("Rock Fountain", "Rock Fountain",                   1.0, 275.00),
        ("Installation",  "Installation of landscape design", 3.0,  50.00),
        ("Rocks",         "Garden Rocks",                    2.0,  22.50),
        ("Pump",          "Fountain Pump",                   1.0,   7.50),
    ],
    # Sonnenschein Family Store - $362.07
    "1037": [
        ("Rock Fountain", "Rock Fountain",                   1.0, 275.00),
        ("Installation",  "Installation of landscape design", 1.0,  50.00),
        ("Rocks",         "Garden Rocks",                    1.0,  22.50),
        ("Soil",          "2 cubic ft. bag",                 1.0,  14.57),
    ],
}


def _invoice_line_items(
    invoice_number: str | None,
    total: float,
    item_map: dict[str, int],
) -> list[dict]:
    """Return InvoiceLine dicts for the given invoice, summing exactly to total.

    Uses the hardcoded per-invoice map when available; falls back to a simple
    2-line split (Rock Fountain + remainder, or Design + remainder) otherwise.
    """
    if total <= 0:
        return []

    raw = _INVOICE_LINE_DATA.get(invoice_number or "")
    if raw:
        return [
            {
                "item_id": item_map.get(name),
                "item_name": name,
                "description": desc,
                "quantity": qty,
                "unit_price": price,
                "amount": round(qty * price, 2),
            }
            for name, desc, qty, price in raw
        ]

    # Fallback: generic split for any invoice not in the map
    if total >= 275.0:
        remainder = round(total - 275.0, 2)
        lines: list[dict] = [{
            "item_id": item_map.get("Rock Fountain"),
            "item_name": "Rock Fountain",
            "description": "Rock Fountain",
            "quantity": 1.0,
            "unit_price": 275.0,
            "amount": 275.0,
        }]
        if remainder > 0.005:
            lines.append({
                "item_id": item_map.get("Installation"),
                "item_name": "Installation",
                "description": "Installation of landscape design",
                "quantity": 1.0,
                "unit_price": remainder,
                "amount": remainder,
            })
        return lines

    qty_d = max(1, int(total / 75.0))
    first = round(min(qty_d * 75.0, total), 2)
    rem = round(max(total - first, 0.0), 2)
    lines = [{
        "item_id": item_map.get("Design"),
        "item_name": "Design",
        "description": "Custom Design",
        "quantity": float(qty_d),
        "unit_price": 75.0,
        "amount": first,
    }]
    if rem > 0.005:
        lines.append({
            "item_id": item_map.get("Trimming"),
            "item_name": "Trimming",
            "description": "Tree and Shrub Trimming",
            "quantity": 1.0,
            "unit_price": rem,
            "amount": rem,
        })
    return lines


def seed_invoice_records(
    db: Session,
    company_id: int,
    item_map: dict[str, int],
) -> int:
    """Create Invoice + InvoiceLine records for every Invoice-type Transaction.

    Must be called AFTER seed_register_transactions so all Transaction rows
    (including those created by the register seeder) are present.
    Idempotent: skips any transaction that already has an Invoice record so it
    is safe to call multiple times without creating duplicates.
    Each Invoice is linked back to its Transaction via transaction_id so the
    edit/view form can load the full detail (customer, dates, line items).
    Line items are crafted to sum exactly to the invoice total.
    Dates are stored as YYYY-MM-DD (ISO); the frontend converts to MM/DD/YYYY.
    """
    from app.models.customer import Customer
    from app.models.invoice import Invoice, InvoiceLine
    from app.models.transaction import Transaction
    from datetime import datetime as _dt, timedelta as _td

    # Build sets for idempotency:
    covered_txn_ids: set[int] = set()
    covered_numbers: set[str] = set()
    for row in (
        db.query(Invoice.transaction_id, Invoice.invoice_number)
        .filter(Invoice.company_id == company_id)
        .all()
    ):
        if row[0] is not None:
            covered_txn_ids.add(row[0])
        if row[1] is not None:
            covered_numbers.add(row[1])

    txns = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == company_id,
            Transaction.txn_type == "Invoice",
        )
        .order_by(Transaction.id)
        .all()
    )

    count = 0
    for txn in txns:
        if txn.id in covered_txn_ids:
            continue
        txn_num = txn.txn_number or ""
        if txn_num and txn_num in covered_numbers:
            continue
        use_invoice_number: str | None = txn_num or None

        invoice_date = txn.txn_date or ""
        due_date = txn.due_date or ""

        # Compute due_date (Net 30) when missing
        if invoice_date and not due_date:
            try:
                d = _dt.strptime(invoice_date, "%Y-%m-%d").date()
                due_date = (d + _td(days=30)).strftime("%Y-%m-%d")
            except ValueError:
                pass

        # Normalise status to a clean Invoice status value
        raw = (txn.status or "").lower()
        if "deposited" in raw:
            status = "Deposited"
        elif "paid" in raw and "partially" not in raw:
            status = "Paid"
        elif "overdue" in raw:
            status = "Overdue"
        else:
            status = "Open"

        # Resolve customer display name -- preserve full "Parent:Child" format
        customer_name = txn.payee_name or ""
        if not customer_name and txn.customer_id:
            cust = db.query(Customer).filter(Customer.id == txn.customer_id).first()
            if cust:
                customer_name = cust.display_name or ""

        total = txn.total or 0.0
        balance_due = txn.balance_due if txn.balance_due is not None else total

        inv = Invoice(
            company_id=company_id,
            transaction_id=txn.id,
            customer_id=txn.customer_id,
            customer_name=customer_name,
            invoice_number=txn.txn_number or None,
            invoice_date=invoice_date,
            due_date=due_date,
            status=status,
            subtotal=total,
            total=total,
            balance_due=balance_due,
        )
        db.add(inv)
        db.flush()

        # Track this number so later duplicates in the same run are skipped
        if txn_num:
            covered_numbers.add(txn_num)

        for j, li in enumerate(_invoice_line_items(txn.txn_number, total, item_map)):
            db.add(InvoiceLine(
                invoice_id=inv.id,
                line_number=j + 1,
                line_type="item",
                item_id=li["item_id"],
                item_name=li["item_name"],
                description=li["description"],
                quantity=li["quantity"],
                unit_price=li["unit_price"],
                amount=li["amount"],
            ))

        count += 1

    db.flush()
    return count
