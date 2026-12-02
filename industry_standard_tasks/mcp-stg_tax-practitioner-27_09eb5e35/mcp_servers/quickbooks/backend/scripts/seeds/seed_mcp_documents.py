"""Seed documented sales adjustments and time entries with live references."""

from decimal import Decimal

from app.models.account import Account
from app.models.credit_memo import CreditMemo, CreditMemoLine
from app.models.customer import Customer
from app.models.employee import Employee
from app.models.item import Item
from app.models.payment_method import PaymentMethod
from app.models.refund_receipt import RefundReceipt, RefundReceiptLine
from app.models.time_activity import TimeActivity
from app.models.transaction import Transaction, TransactionLine
from app.models.vendor import Vendor
from sqlalchemy.orm import Session


def seed_mcp_documents(db: Session, company_id: int) -> None:
    """Fill empty document tables without replacing user-created records."""
    customer = db.query(Customer).filter_by(
        company_id=company_id, display_name="Amy's Bird Sanctuary"
    ).one()
    pest_control = db.query(Item).filter_by(
        company_id=company_id, name="Pest Control"
    ).one()
    hours = db.query(Item).filter_by(company_id=company_id, name="Hours").one()
    employee = db.query(Employee).filter_by(
        company_id=company_id, display_name="Emily Platt"
    ).one()

    if not db.query(CreditMemo.id).filter_by(company_id=company_id).first():
        credit = CreditMemo(
            company_id=company_id,
            customer_id=customer.id,
            customer_name=customer.display_name,
            customer_email=customer.email,
            credit_memo_number="CM-2026-0813",
            credit_memo_date="2026-08-13",
            status="Open",
            subtotal=Decimal("100.00"),
            total=Decimal("100.00"),
            balance_due=Decimal("100.00"),
            note_to_customer="Credit for the follow-up pest control visit.",
            memo_on_statement="Service adjustment for August visit",
        )
        credit.lines.append(CreditMemoLine(
            line_number=1,
            line_type="item",
            item_id=pest_control.id,
            item_name=pest_control.name,
            quantity=1,
            unit_price=Decimal("100.00"),
            amount=Decimal("100.00"),
            tax=False,
        ))
        db.add(credit)

    if not db.query(RefundReceipt.id).filter_by(company_id=company_id).first():
        payment_method = db.query(PaymentMethod).filter_by(
            company_id=company_id, name="Visa"
        ).first()
        account = db.query(Account).filter_by(
            company_id=company_id, name="Checking"
        ).one()
        if payment_method is None:
            raise ValueError("Visa payment method must exist before refund receipts")
        refund = RefundReceipt(
            company_id=company_id,
            customer_id=customer.id,
            customer_name=customer.display_name,
            customer_email=customer.email,
            refund_receipt_number="RR-2026-0829",
            refund_receipt_date="2026-08-29",
            status="Sent",
            payment_method_id=payment_method.id,
            payment_method_name=payment_method.name,
            refund_from_account_id=account.id,
            refund_from_account_name=account.name,
            subtotal=Decimal("87.50"),
            total=Decimal("87.50"),
            balance_due=Decimal("87.50"),
            note_to_customer="Refund for the ineffective pest control treatment.",
        )
        refund.lines.append(RefundReceiptLine(
            line_number=1,
            line_type="item",
            item_id=pest_control.id,
            item_name=pest_control.name,
            description="Refund - Pest control was ineffective",
            quantity=Decimal("2.50"),
            unit_price=Decimal("35.00"),
            amount=Decimal("87.50"),
            tax=False,
        ))
        db.add(refund)

    if not db.query(Transaction.id).filter_by(
        company_id=company_id, txn_type="Purchase Order", txn_number="PO-2026-0901"
    ).first():
        vendor = db.query(Vendor).filter_by(
            company_id=company_id,
            display_name="Norton Lumber and Building Materials",
        ).one()
        pump = db.query(Item).filter_by(company_id=company_id, name="Pump").one()
        order = Transaction(
            company_id=company_id,
            txn_type="Purchase Order",
            txn_number="PO-2026-0901",
            txn_date="2026-09-01",
            due_date="2026-10-01",
            vendor_id=vendor.id,
            payee_name=vendor.display_name,
            status="Open",
            memo="Replacement pumps for fountain maintenance",
            subtotal=225.0,
            total=225.0,
            balance_due=225.0,
        )
        order.lines.append(TransactionLine(
            line_number=1,
            item_id=pump.id,
            description="Three replacement fountain pumps",
            quantity=3,
            unit_price=75.0,
            amount=225.0,
            billable=False,
            tax=False,
        ))
        db.add(order)

    if not db.query(Transaction.id).filter_by(
        company_id=company_id, txn_type="Bill", txn_number="BILL-2026-0901"
    ).first():
        vendor = db.query(Vendor).filter_by(
            company_id=company_id,
            display_name="Norton Lumber and Building Materials",
        ).one()
        pump = db.query(Item).filter_by(company_id=company_id, name="Pump").one()
        bill = Transaction(
            company_id=company_id,
            txn_type="Bill",
            txn_number="BILL-2026-0901",
            txn_date="2026-09-01",
            due_date="2026-10-01",
            vendor_id=vendor.id,
            payee_name=vendor.display_name,
            status="Open",
            memo="Replacement pump for fountain maintenance",
            subtotal=75.0,
            total=75.0,
            balance_due=75.0,
        )
        bill.lines.append(TransactionLine(
            line_number=1,
            item_id=pump.id,
            description="Replacement fountain pump",
            quantity=1,
            unit_price=75.0,
            amount=75.0,
            billable=False,
            tax=False,
        ))
        db.add(bill)

    if not db.query(TimeActivity.id).filter_by(company_id=company_id).first():
        db.add_all([
            TimeActivity(
                company_id=company_id,
                name_type="Employee",
                employee_id=employee.id,
                service_id=hours.id,
                billable=False,
                hourly_rate=0,
                taxable=False,
                start_date="2026-09-25",
                duration="02:00",
                notes="Equipment maintenance and scheduling",
            ),
            TimeActivity(
                company_id=company_id,
                name_type="Employee",
                employee_id=employee.id,
                customer_id=customer.id,
                service_id=pest_control.id,
                billable=True,
                hourly_rate=35,
                taxable=False,
                start_date="2026-08-28",
                duration="03:00",
                notes="Pest control follow-up",
            ),
        ])

    # A collection of one row proves a shape but not a LIST: `search_credit_memos`,
    # `search_refund_receipts` and `search_time_activities` are answered from these tables, and
    # a single row hides paging, ordering and per-row optional fields. Keyed by document number
    # so a re-run after `pnpm reset` inserts nothing twice.
    # Prefer customers that HAVE an address: `BillAddr` is nested onto a document from its
    # customer, so a document owned by an address-less customer can never exhibit the field.
    extra_customers = db.query(Customer).filter(
        Customer.company_id == company_id, Customer.id != customer.id,
        Customer.billing_city.isnot(None),
    ).order_by(Customer.id).limit(3).all() or db.query(Customer).filter(
        Customer.company_id == company_id, Customer.id != customer.id
    ).order_by(Customer.id).limit(3).all() or [customer]

    for index, (number, date, amount, note) in enumerate([
        ("CM-2026-0902", "2026-09-02", "45.00", "Goodwill credit for a delayed visit."),
        ("CM-2026-0918", "2026-09-18", "210.00", "Credit for duplicate September billing."),
    ]):
        if db.query(CreditMemo.id).filter_by(
            company_id=company_id, credit_memo_number=number
        ).first():
            continue
        target = extra_customers[index % len(extra_customers)]
        memo = CreditMemo(
            company_id=company_id, customer_id=target.id,
            customer_name=target.display_name, customer_email=target.email,
            credit_memo_number=number, credit_memo_date=date, status="Open",
            subtotal=Decimal(amount), total=Decimal(amount), balance_due=Decimal(amount),
            note_to_customer=note,
        )
        memo.lines.append(CreditMemoLine(
            line_number=1, line_type="item", item_id=pest_control.id,
            item_name=pest_control.name, quantity=1,
            unit_price=Decimal(amount), amount=Decimal(amount), tax=False,
        ))
        db.add(memo)

    refund_account = db.query(Account).filter_by(company_id=company_id, name="Checking").one()
    refund_method = db.query(PaymentMethod).filter_by(company_id=company_id, name="Visa").first()
    for index, (number, date, amount, note) in enumerate([
        ("RR-2026-0905", "2026-09-05", "120.00", "Refund for a cancelled September service."),
        ("RR-2026-0921", "2026-09-21", "64.25", "Partial refund for a short visit."),
    ]):
        if db.query(RefundReceipt.id).filter_by(
            company_id=company_id, refund_receipt_number=number
        ).first():
            continue
        target = extra_customers[index % len(extra_customers)]
        receipt = RefundReceipt(
            company_id=company_id, customer_id=target.id,
            customer_name=target.display_name, customer_email=target.email,
            refund_receipt_number=number, refund_receipt_date=date, status="Sent",
            payment_method_id=refund_method.id if refund_method else None,
            payment_method_name=refund_method.name if refund_method else None,
            refund_from_account_id=refund_account.id,
            refund_from_account_name=refund_account.name,
            subtotal=Decimal(amount), total=Decimal(amount), balance_due=Decimal(amount),
            note_to_customer=note,
        )
        receipt.lines.append(RefundReceiptLine(
            line_number=1, line_type="item", item_id=pest_control.id,
            item_name=pest_control.name, description=note,
            quantity=Decimal("1"), unit_price=Decimal(amount), amount=Decimal(amount), tax=False,
        ))
        db.add(receipt)

    for note, date, duration, rate, billable in [
        ("Quarterly inspection", "2026-09-10", "01:30", 40, True),
        ("Site survey for new contract", "2026-09-16", "04:00", 55, True),
        ("Internal training", "2026-09-19", "02:30", 0, False),
    ]:
        if db.query(TimeActivity.id).filter_by(
            company_id=company_id, notes=note
        ).first():
            continue
        db.add(TimeActivity(
            company_id=company_id, name_type="Employee", employee_id=employee.id,
            customer_id=customer.id if billable else None,
            service_id=pest_control.id if billable else hours.id,
            billable=billable, hourly_rate=rate, taxable=False,
            start_date=date, duration=duration, notes=note,
        ))

    db.flush()
