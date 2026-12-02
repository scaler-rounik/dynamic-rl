"""Seed rows that exercise optional fields no existing row populates.

WHY
---
A field QuickBooks sends only when the row has a value cannot be demonstrated by a row that
lacks it. Only 10 of 36 customers carry a first name, so a sampled read of the customer list
misses `GivenName`/`FamilyName` entirely and reads as though the serialiser drops them — it does
not (customer 4 returns `Diego`/`Rodriguez`). Same story for an expense with no account
reference and an invoice nothing has paid, which is what leaves `AccountRef` and `LinkedTxn`
unexercised.

This ADDS rows and never edits one. The delivered seed is the ground truth other gates measure
against, so changing a row there would move a target they all trust. Guarded on a natural key,
so a re-run after `pnpm reset` inserts nothing twice.
"""

from app.models.account import Account
from app.models.credit_memo import CreditMemo, CreditMemoLine
from app.models.customer import Customer
from app.models.invoice import Invoice, InvoiceLine
from app.models.item import Item
from app.models.payment_method import PaymentMethod
from app.models.refund_receipt import RefundReceipt, RefundReceiptLine
from app.models.sales_receipt import SalesReceipt, SalesReceiptLine
from app.models.transaction import Transaction, TransactionLine
from app.models.vendor import Vendor
from sqlalchemy.orm import Session

# (display, given, family, company, email, phone, line1, city, state, zip)
_NAMED_CUSTOMERS = [
    ("Priya Raman", "Priya", "Raman", "Raman Design Studio", "priya@ramandesign.com",
     "(415) 555-0163", "980 Howard St", "San Francisco", "CA", "94103"),
    ("Marcus Webb", "Marcus", "Webb", "Webb Consulting", "marcus@webbconsulting.com",
     "(510) 555-0184", "1450 Shattuck Ave", "Berkeley", "CA", "94709"),
    ("Elena Fischer", "Elena", "Fischer", "Fischer Interiors", "elena@fischerinteriors.com",
     "(650) 555-0129", "77 Laurel St", "San Carlos", "CA", "94070"),
]


def seed_mcp_coverage(db: Session, company_id: int) -> int:
    """Add the rows that exercise otherwise-unexercised optional fields."""
    added = 0

    existing = {
        name for (name,) in db.query(Customer.display_name).filter(
            Customer.company_id == company_id).all()
    }
    named: list[Customer] = []
    for display, given, family, company, email, phone, line1, city, state, postal in _NAMED_CUSTOMERS:
        if display in existing:
            row = db.query(Customer).filter_by(
                company_id=company_id, display_name=display).first()
            if row is not None:
                named.append(row)
            continue
        row = Customer(
            company_id=company_id, display_name=display, company_name=company,
            first_name=given, last_name=family, email=email, phone=phone,
            billing_address=line1, billing_city=city, billing_state=state,
            billing_zip=postal, billing_country="USA",
        )
        db.add(row)
        named.append(row)
        added += 1
    db.flush()

    address_name = "Nadia Malik"
    addressed = db.query(Customer).filter_by(
        company_id=company_id, display_name=address_name
    ).first()
    if addressed is None:
        addressed = Customer(
            company_id=company_id, display_name=address_name,
            first_name="Nadia", last_name="Malik", company_name="Malik Studio",
            email="nadia@malikstudio.com",
            billing_address="280 Townsend St", billing_street1="280 Townsend St",
            billing_city="San Francisco",
            billing_state="CA", billing_zip="94107",
            shipping_address="280 Townsend St", shipping_city="San Francisco",
            shipping_state="CA", shipping_zip="94107",
            shipping_same_as_billing=True,
        )
        db.add(addressed)
        db.flush()
        added += 1

    business_name = "Cedar Ridge Repairs"
    business = db.query(Customer).filter_by(
        company_id=company_id, display_name=business_name
    ).first()
    if business is None:
        business = Customer(
            company_id=company_id, display_name=business_name,
            company_name=business_name, email="office@cedarridgerepairs.com",
            billing_address="93 Ralston Ave", billing_street2="Unit B",
            billing_city="Belmont",
            billing_state="CA", billing_zip="94002",
            shipping_address="93 Ralston Ave", shipping_city="Belmont",
            shipping_state="CA", shipping_zip="94002",
            shipping_same_as_billing=True,
        )
        db.add(business)
        db.flush()
        added += 1

    item = db.query(Item).filter(Item.company_id == company_id).first()
    if item:
        if not db.query(RefundReceipt.id).filter_by(
            company_id=company_id, refund_receipt_number="RR-MCP-ADDRESS"
        ).first():
            refund = RefundReceipt(
                company_id=company_id, customer_id=addressed.id,
                customer_name=addressed.display_name,
                refund_receipt_number="RR-MCP-ADDRESS",
                refund_receipt_date="2026-09-19", status="Saved",
                subtotal=35, total=35, balance_due=0,
            )
            refund.lines.append(RefundReceiptLine(
                line_number=1, item_id=item.id, item_name=item.name,
                description="Studio supplies refund", quantity=1, unit_price=35,
                amount=35, tax=False,
            ))
            db.add(refund)
            added += 1
        if not db.query(CreditMemo.id).filter_by(
            company_id=company_id, credit_memo_number="CM-MCP-ADDRESS"
        ).first():
            credit = CreditMemo(
                company_id=company_id, customer_id=addressed.id,
                customer_name=addressed.display_name,
                credit_memo_number="CM-MCP-ADDRESS",
                credit_memo_date="2026-09-19", status="Open",
                subtotal=45, total=45, balance_due=45,
            )
            credit.lines.append(CreditMemoLine(
                line_number=1, item_id=item.id, item_name=item.name,
                description="Design credit", quantity=1, unit_price=45,
                amount=45, tax=False,
            ))
            db.add(credit)
            added += 1
        if not db.query(Invoice.id).filter_by(
            company_id=company_id, invoice_number="INV-MCP-ADDRESS"
        ).first():
            invoice = Invoice(
                company_id=company_id, customer_id=addressed.id,
                customer_name=addressed.display_name,
                invoice_number="INV-MCP-ADDRESS", invoice_date="2026-09-19",
                due_date="2026-10-19", status="Draft",
                subtotal=90, total=90, balance_due=90,
            )
            invoice.lines.append(InvoiceLine(
                line_number=1, item_id=item.id, item_name=item.name,
                description="Design consultation", quantity=1, unit_price=90,
                amount=90, tax=False,
            ))
            db.add(invoice)
            added += 1
        if not db.query(Invoice.id).filter_by(
            company_id=company_id, invoice_number="INV-MCP-POSTAL"
        ).first():
            invoice = Invoice(
                company_id=company_id, customer_id=business.id,
                customer_name=business.display_name,
                invoice_number="INV-MCP-POSTAL", invoice_date="2026-09-21",
                due_date="2026-10-21", status="Draft",
                subtotal=120, total=120, balance_due=120,
            )
            invoice.lines.append(InvoiceLine(
                line_number=1, item_id=item.id, item_name=item.name,
                description="Fixture repair", quantity=2, unit_price=60,
                amount=120, tax=False,
            ))
            db.add(invoice)
            added += 1

    # An expense posted to a named account: `AccountRef` only appears on a purchase that
    # actually carries one, and the seeded expenses leave `account_id` null.
    expense_account = db.query(Account).filter(
        Account.company_id == company_id, Account.account_type == "Expense").first()
    bank = db.query(Account).filter(
        Account.company_id == company_id, Account.account_type == "Bank").first()
    vendor = db.query(Vendor).filter(Vendor.company_id == company_id).first()
    if expense_account and bank and vendor and not db.query(Transaction.id).filter_by(
        company_id=company_id, txn_type="Expense", txn_number="EXP-MCP-0001"
    ).first():
        expense = Transaction(
            company_id=company_id, txn_type="Expense", txn_number="EXP-MCP-0001",
            txn_date="2026-09-12", account_id=bank.id, vendor_id=vendor.id,
            payee_name=vendor.display_name, status="Paid",
            memo="Office supplies posted to an expense account",
            subtotal=64.0, total=64.0, balance_due=0.0,
        )
        expense.lines.append(TransactionLine(
            line_number=1, account_id=expense_account.id,
            description="Printer paper and toner", amount=64.0,
            billable=False, tax=False,
        ))
        db.add(expense)
        added += 1

    # An invoice with a payment applied to it: `LinkedTxn` is the link between the two, and it
    # is absent from an invoice nothing has paid.
    item = db.query(Item).filter(Item.company_id == company_id).first()
    if named and item and not db.query(Transaction.id).filter_by(
        company_id=company_id, txn_type="Invoice", txn_number="INV-MCP-0001"
    ).first():
        customer = named[0]
        invoice = Transaction(
            company_id=company_id, txn_type="Invoice", txn_number="INV-MCP-0001",
            txn_date="2026-09-14", due_date="2026-10-14",
            customer_id=customer.id, status="Paid",
            memo="Design retainer", subtotal=300.0, total=300.0, balance_due=0.0,
        )
        invoice.lines.append(TransactionLine(
            line_number=1, item_id=item.id, description="Design retainer",
            quantity=1, unit_price=300.0, amount=300.0, billable=False, tax=False,
        ))
        db.add(invoice)
        db.flush()
        db.add(Transaction(
            company_id=company_id, txn_type="Payment", txn_number="PMT-MCP-0001",
            txn_date="2026-09-20", customer_id=customer.id,
            account_id=bank.id if bank else None,
            reference_no="CHK-20412",           # exercises PaymentRefNum
            source_txn_id=invoice.id,           # the link LinkedTxn is built from
            status="Closed", memo="Payment for INV-MCP-0001",
            subtotal=300.0, total=300.0, balance_due=0.0,
        ))
        added += 2

    # A vendor with every optional contact field set. The serialiser already maps Title,
    # Suffix, WebAddr, Fax, Mobile, AcctNum, MiddleName and BillRate, but not one seeded vendor
    # carries them (suffix/title/website are 0/34), so the fields could never appear in a
    # response and read as though the mapping were missing.
    if not db.query(Vendor.id).filter_by(
        company_id=company_id, display_name="Whitfield Supply Co"
    ).first():
        db.add(Vendor(
            company_id=company_id, display_name="Whitfield Supply Co",
            company_name="Whitfield Supply Company",
            title="Mr", first_name="Alan", middle_name="R", last_name="Whitfield", suffix="Jr",
            name_to_print_on_checks="Whitfield Supply Co",
            website="https://whitfieldsupply.example.com",
            fax="(415) 555-0177", mobile_number="(415) 555-0188",
            other_phone="(415) 555-0199", account_no="WSC-4417",
            billing_rate=95.0, terms="Net 30", ein="94-1234567", track_1099=True,
            notes="Primary supplier for fixtures and fittings.",
            address="1200 Bryant St", billing_address_line1="1200 Bryant St",
            billing_address_city="San Francisco", billing_address_state="CA",
            billing_address_zip="94103", billing_address_country="USA",
            city="San Francisco", state="CA", zip_code="94103", country="USA",
        ))
        added += 1

    # A payment carrying a memo: `PrivateNote` is only present when the row has one.
    if named and bank and not db.query(Transaction.id).filter_by(
        company_id=company_id, txn_type="Payment", txn_number="PMT-MCP-0002"
    ).first():
        db.add(Transaction(
            company_id=company_id, txn_type="Payment", txn_number="PMT-MCP-0002",
            txn_date="2026-09-22", customer_id=named[0].id, account_id=bank.id,
            reference_no="CHK-20655", status="Closed",
            memo="Partial payment against the September retainer",
            subtotal=75.0, total=75.0, balance_due=0.0,
        ))
        added += 1

    # A document whose customer has no address cannot show `BillAddr`, and every seeded sales
    # receipt points at an address-less customer — so the nested address the vendor returns was
    # unreachable even though the serialiser builds it. Give the addressed customers documents.
    if named and item:
        customer = named[0]
        deposit = db.query(Account).filter(
            Account.company_id == company_id, Account.account_type == "Bank").first()
        method = db.query(PaymentMethod).filter(
            PaymentMethod.company_id == company_id).first()
        if not db.query(SalesReceipt.id).filter_by(
            company_id=company_id, receipt_number="SR-MCP-0001"
        ).first():
            receipt = SalesReceipt(
                company_id=company_id, customer_id=customer.id,
                customer_name=customer.display_name, customer_email=customer.email,
                receipt_number="SR-MCP-0001", receipt_date="2026-09-18", status="Paid",
                payment_method_id=method.id if method else None,
                payment_method_name=method.name if method else None,
                deposit_to_account_id=deposit.id if deposit else None,
                deposit_to_account_name=deposit.name if deposit else None,
                reference_no="SR-REF-4471",
                subtotal=150.0, total=150.0, amount_received=150.0, balance_due=0.0,
                message_on_receipt="Thank you for your business.",
            )
            receipt.lines.append(SalesReceiptLine(
                line_number=1, item_id=item.id, item_name=item.name,
                description="Design consultation", quantity=1,
                unit_price=150.0, amount=150.0, tax=False,
            ))
            db.add(receipt)
            added += 1

    if not db.query(Customer.id).filter_by(
        company_id=company_id, display_name="Nadia Ellis"
    ).first():
        db.add(Customer(
            company_id=company_id, display_name="Nadia Ellis",
            first_name="Nadia", middle_name="Rose", last_name="Ellis",
            company_name="Ellis Studio", email="nadia@ellis-studio.com",
        ))
        added += 1

    if not db.query(Vendor.id).filter_by(
        company_id=company_id, display_name="Cedar Printworks"
    ).first():
        db.add(Vendor(
            company_id=company_id, display_name="Cedar Printworks",
            first_name="Mara", middle_name="Jean", last_name="Cole",
            company_name="Cedar Printworks", account_no="CP-3841",
            billing_rate="85.50", fax="(415) 555-0188",
            mobile_number="(415) 555-0199",
        ))
        added += 1

    if not db.query(Item.id).filter_by(
        company_id=company_id, name="Archival Paper Stock"
    ).first():
        db.add(Item(
            company_id=company_id, name="Archival Paper Stock",
            item_type="Inventory", description="Acid-free archival paper",
            purchase_description="100-sheet archival paper packs",
            sales_price=28.0, cost=16.0, qty_on_hand=24.0,
        ))
        added += 1

    # Linked receipt detail requires a deposit pointing at the receipt's mirror.
    # Add a separate document rather than retroactively changing seeded receipts.
    if named and item and bank and not db.query(SalesReceipt.id).filter_by(
        company_id=company_id, receipt_number="SR-MCP-LINK-0001"
    ).first():
        customer = named[0]
        receipt = SalesReceipt(
            company_id=company_id, customer_id=customer.id,
            customer_name=customer.display_name, receipt_number="SR-MCP-LINK-0001",
            receipt_date="2026-09-22", status="Paid", deposit_to_account_id=bank.id,
            deposit_to_account_name=bank.name, subtotal=75.0, total=75.0,
            amount_received=75.0, balance_due=0.0,
        )
        receipt.lines.append(SalesReceiptLine(
            line_number=1, item_id=item.id, item_name=item.name,
            description="Design consultation", quantity=1, unit_price=75.0,
            amount=75.0, tax=False,
        ))
        db.add(receipt)
        mirror = Transaction(
            company_id=company_id, txn_type="Sales Receipt",
            txn_number=receipt.receipt_number, txn_date=receipt.receipt_date,
            customer_id=customer.id, account_id=bank.id, status="Paid",
            subtotal=75.0, total=75.0, balance_due=0.0,
        )
        db.add(mirror)
        db.flush()
        receipt.transaction_id = mirror.id
        db.add(Transaction(
            company_id=company_id, txn_type="Deposit",
            txn_number="DEP-MCP-RECEIPT-0001", txn_date="2026-09-23",
            account_id=bank.id, source_txn_id=mirror.id, status="Cleared",
            subtotal=75.0, total=75.0, balance_due=0.0,
        ))
        added += 3

    # A one-line bill gives the payment source an unambiguous line-level link.
    payable = db.query(Account).filter(
        Account.company_id == company_id,
        Account.account_type == "Accounts payable (A/P)",
    ).first()
    card = db.query(Account).filter(
        Account.company_id == company_id, Account.account_type == "Credit Card"
    ).first()
    for suffix, payment_account in (("CHECK", bank), ("CARD", card)):
        bill_number = f"BILL-MCP-{suffix}-0001"
        payment_number = f"BP-MCP-{suffix}-0001"
        bill = db.query(Transaction).filter_by(
            company_id=company_id, txn_type="Bill", txn_number=bill_number,
        ).first()
        if item and vendor and payable and payment_account and bill is None:
            bill = Transaction(
                company_id=company_id, txn_type="Bill", txn_number=bill_number,
                txn_date="2026-09-19", due_date="2026-10-19",
                vendor_id=vendor.id, account_id=payable.id, status="Paid",
                subtotal=85.0, total=85.0, balance_due=0.0,
            )
            bill.lines.append(TransactionLine(
                line_number=1, item_id=item.id, description="Maintenance supplies",
                quantity=1, unit_price=85.0, amount=85.0, billable=False, tax=False,
            ))
            db.add(bill)
            db.flush()
            added += 1
        if bill and payment_account and not db.query(Transaction.id).filter_by(
            company_id=company_id, txn_type="Bill Payment", txn_number=payment_number,
        ).first():
            db.add(Transaction(
                company_id=company_id, txn_type="Bill Payment",
                txn_number=payment_number, txn_date="2026-09-21",
                vendor_id=vendor.id if vendor else None,
                account_id=payment_account.id, source_txn_id=bill.id,
                status="Paid", subtotal=85.0, total=85.0, balance_due=0.0,
            ))
            added += 1

    method = db.query(PaymentMethod).filter(
        PaymentMethod.company_id == company_id,
        PaymentMethod.name == "Check",
    ).first()
    if named and bank and method and not db.query(Transaction.id).filter_by(
        company_id=company_id, txn_type="Payment", txn_number="PMT-MCP-LINK-0001",
    ).first():
        payment = Transaction(
            company_id=company_id, txn_type="Payment",
            txn_number="PMT-MCP-LINK-0001", txn_date="2026-09-21",
            customer_id=named[0].id, account_id=bank.id,
            payment_method_id=method.id, status="Closed",
            subtotal=42.0, total=42.0, balance_due=0.0,
        )
        db.add(payment)
        db.flush()
        db.add(Transaction(
            company_id=company_id, txn_type="Deposit",
            txn_number="DEP-MCP-PAYMENT-0001", txn_date="2026-09-22",
            account_id=bank.id, source_txn_id=payment.id,
            status="Cleared", subtotal=42.0, total=42.0, balance_due=0.0,
        ))
        added += 2

    return added
