"""Seed data for Inventory and Team sections."""

from decimal import Decimal

from app.db.session import SessionLocal
from app.models.category import Category
from app.models.contractor import Contractor, ContractorPayment
from app.models.employee import Employee
from app.models.transaction import Transaction, TransactionLine

COMPANY_ID = 1


def _exists(db, model, **filters):
    return db.query(model).filter_by(company_id=COMPANY_ID, **filters).first() is not None


def seed_employees(db):
    employees = [
        {"display_name": "Emily Parker", "first_name": "Emily", "last_name": "Parker", "email": "emily@craigs.com", "phone": "(650) 555-1234", "status": "active", "hire_date": "2024-03-15"},
        {"display_name": "John Martinez", "first_name": "John", "last_name": "Martinez", "email": "john@craigs.com", "phone": "(650) 555-2345", "status": "active", "hire_date": "2023-06-01"},
        {"display_name": "Sarah Chen", "first_name": "Sarah", "last_name": "Chen", "email": "sarah@craigs.com", "phone": "(650) 555-3456", "status": "active", "hire_date": "2025-01-10"},
        {"display_name": "Mike Wilson", "first_name": "Mike", "last_name": "Wilson", "email": "mike@craigs.com", "phone": "(650) 555-4567", "status": "inactive", "hire_date": "2022-09-20"},
    ]
    for emp in employees:
        if not _exists(db, Employee, display_name=emp["display_name"]):
            db.add(Employee(company_id=COMPANY_ID, **emp))
    db.flush()
    print(f"  Employees: seeded {len(employees)} records")


def seed_contractors(db):
    contractors = [
        {"display_name": "Alex Rivera", "first_name": "Alex", "last_name": "Rivera", "email": "alex.rivera@email.com", "contractor_type": "Individual", "status": "active", "w9_status": "received", "address_line1": "456 Oak Ave", "address_city": "San Jose", "address_state": "CA", "address_zip": "95112"},
        {"display_name": "Jordan Design Co", "first_name": "Jordan", "last_name": "", "email": "jordan@designco.com", "contractor_type": "Business", "status": "active", "w9_status": "received", "address_line1": "789 Elm St", "address_city": "Palo Alto", "address_state": "CA", "address_zip": "94301"},
        {"display_name": "Pat Landscaping", "first_name": "Pat", "last_name": "Green", "email": "pat@landscaping.net", "contractor_type": "Individual", "status": "active", "w9_status": "missing", "address_line1": "321 Pine Rd", "address_city": "Mountain View", "address_state": "CA", "address_zip": "94040"},
    ]
    for c in contractors:
        if not _exists(db, Contractor, display_name=c["display_name"]):
            db.add(Contractor(company_id=COMPANY_ID, **c))
    db.flush()
    print(f"  Contractors: seeded {len(contractors)} records")


def seed_contractor_payments(db):
    alex = db.query(Contractor).filter_by(company_id=COMPANY_ID, display_name="Alex Rivera").first()
    jordan = db.query(Contractor).filter_by(company_id=COMPANY_ID, display_name="Jordan Design Co").first()
    if not alex or not jordan:
        return

    payments = [
        {"contractor_id": alex.id, "pay_date": "2026-02-15", "payment_type": "Check", "pay_method": "Check", "pay_status": "Paid", "category": "Subcontractor", "amount": Decimal("1500.00")},
        {"contractor_id": jordan.id, "pay_date": "2026-03-01", "payment_type": "Direct deposit", "pay_method": "ACH", "pay_status": "Paid", "category": "Design Services", "amount": Decimal("2750.00")},
    ]
    existing = db.query(ContractorPayment).filter(ContractorPayment.contractor_id.in_([alex.id, jordan.id])).count()
    if existing == 0:
        for p in payments:
            db.add(ContractorPayment(**p))
        db.flush()
    print(f"  Contractor payments: seeded {len(payments)} records")


def seed_categories(db):
    categories = [
        {"name": "Design", "parent_id": None},
        {"name": "Fountains", "parent_id": None},  # will be updated to sub of Design
        {"name": "Landscaping", "parent_id": None},
        {"name": "Sprinklers", "parent_id": None},  # will be updated to sub of Landscaping
        {"name": "Pest Control", "parent_id": None},
    ]
    for cat in categories:
        if not _exists(db, Category, name=cat["name"]):
            db.add(Category(company_id=COMPANY_ID, **cat))
    db.flush()

    # Set parent relationships
    design = db.query(Category).filter_by(company_id=COMPANY_ID, name="Design").first()
    fountains = db.query(Category).filter_by(company_id=COMPANY_ID, name="Fountains").first()
    landscaping = db.query(Category).filter_by(company_id=COMPANY_ID, name="Landscaping").first()
    sprinklers = db.query(Category).filter_by(company_id=COMPANY_ID, name="Sprinklers").first()
    if design and fountains and not fountains.parent_id:
        fountains.parent_id = design.id
    if landscaping and sprinklers and not sprinklers.parent_id:
        sprinklers.parent_id = landscaping.id
    db.flush()
    print("  Categories: seeded 5 records")


def seed_sales_orders(db):
    existing = db.query(Transaction).filter_by(company_id=COMPANY_ID, txn_type="Sales Order").count()
    if existing > 0:
        print(f"  Sales Orders: {existing} already exist, skipping")
        return

    orders = [
        {"txn_number": "1001", "txn_date": "2026-03-10", "due_date": "2026-04-09", "customer_id": 1, "status": "Open", "payee_name": "Amy's Bird Sanctuary", "memo": "Garden fountain installation", "subtotal": 1250.0, "tax_amount": 0, "total": 1250.0, "balance_due": 1250.0},
        {"txn_number": "1002", "txn_date": "2026-03-05", "due_date": "2026-04-04", "customer_id": 2, "status": "Open", "payee_name": "Bill's Windsurf Shop", "memo": "Landscaping services", "subtotal": 875.0, "tax_amount": 0, "total": 875.0, "balance_due": 875.0},
        {"txn_number": "1003", "txn_date": "2026-02-20", "due_date": "2026-03-22", "customer_id": 5, "status": "Open", "payee_name": "Dukes Basketball Camp", "memo": "Sprinkler system install", "subtotal": 2100.0, "tax_amount": 0, "total": 2100.0, "balance_due": 2100.0},
    ]
    lines_data = [
        [{"line_number": 1, "item_id": 4, "description": "Rock Fountain", "quantity": 1, "unit_price": 750.0, "amount": 750.0},
         {"line_number": 2, "item_id": 3, "description": "Pump", "quantity": 1, "unit_price": 500.0, "amount": 500.0}],
        [{"line_number": 1, "description": "Landscaping design consultation", "quantity": 5, "unit_price": 175.0, "amount": 875.0}],
        [{"line_number": 1, "item_id": 14, "description": "Sprinkler Heads", "quantity": 20, "unit_price": 45.0, "amount": 900.0},
         {"line_number": 2, "item_id": 15, "description": "Sprinkler Pipes", "quantity": 12, "unit_price": 100.0, "amount": 1200.0}],
    ]

    for order, lines in zip(orders, lines_data):
        txn = Transaction(company_id=COMPANY_ID, txn_type="Sales Order", **order)
        db.add(txn)
        db.flush()
        for line in lines:
            db.add(TransactionLine(transaction_id=txn.id, **line))
    db.flush()
    print("  Sales Orders: seeded 3 records")


def seed_item_receipts(db):
    existing = db.query(Transaction).filter_by(company_id=COMPANY_ID, txn_type="Item Receipt").count()
    if existing > 0:
        print(f"  Item Receipts: {existing} already exist, skipping")
        return

    receipts = [
        {"txn_number": "1001", "txn_date": "2026-03-12", "vendor_id": 1, "status": "Open", "payee_name": "Bob's Burger Joint", "subtotal": 500.0, "tax_amount": 0, "total": 500.0, "balance_due": 500.0},
        {"txn_number": "1002", "txn_date": "2026-03-08", "vendor_id": 5, "status": "Open", "payee_name": "Chin's Gas and Oil", "subtotal": 325.0, "tax_amount": 0, "total": 325.0, "balance_due": 325.0},
        {"txn_number": "1003", "txn_date": "2026-02-28", "vendor_id": 2, "status": "Open", "payee_name": "Books by Bessie", "subtotal": 1200.0, "tax_amount": 0, "total": 1200.0, "balance_due": 1200.0},
    ]
    lines_data = [
        [{"line_number": 1, "item_id": 3, "description": "Pump", "quantity": 5, "unit_price": 100.0, "amount": 500.0}],
        [{"line_number": 1, "item_id": 14, "description": "Sprinkler Heads", "quantity": 25, "unit_price": 13.0, "amount": 325.0}],
        [{"line_number": 1, "item_id": 4, "description": "Rock Fountain", "quantity": 3, "unit_price": 275.0, "amount": 825.0},
         {"line_number": 2, "item_id": 15, "description": "Sprinkler Pipes", "quantity": 5, "unit_price": 75.0, "amount": 375.0}],
    ]

    for receipt, lines in zip(receipts, lines_data):
        txn = Transaction(company_id=COMPANY_ID, txn_type="Item Receipt", **receipt)
        db.add(txn)
        db.flush()
        for line in lines:
            db.add(TransactionLine(transaction_id=txn.id, **line))
    db.flush()
    print("  Item Receipts: seeded 3 records")


def seed_purchase_orders(db):
    existing = db.query(Transaction).filter_by(company_id=COMPANY_ID, txn_type="Purchase Order").count()
    if existing > 0:
        print(f"  Purchase Orders: {existing} already exist, skipping")
        return

    orders = [
        {"txn_number": "2001", "txn_date": "2026-03-01", "due_date": "2026-03-31", "vendor_id": 1, "status": "Open", "payee_name": "Bob's Burger Joint", "memo": "Monthly fountain supplies", "subtotal": 1575.0, "tax_amount": 0, "total": 1575.0, "balance_due": 1575.0},
        {"txn_number": "2002", "txn_date": "2026-02-25", "due_date": "2026-03-27", "vendor_id": 5, "status": "Open", "payee_name": "Chin's Gas and Oil", "memo": "Sprinkler parts restock", "subtotal": 960.0, "tax_amount": 0, "total": 960.0, "balance_due": 960.0},
        {"txn_number": "2003", "txn_date": "2026-02-15", "due_date": "2026-03-17", "vendor_id": 2, "status": "Closed", "payee_name": "Books by Bessie", "memo": "Design materials", "subtotal": 450.0, "tax_amount": 0, "total": 450.0, "balance_due": 0.0},
    ]
    lines_data = [
        [{"line_number": 1, "item_id": 4, "description": "Rock Fountain", "quantity": 3, "unit_price": 275.0, "amount": 825.0},
         {"line_number": 2, "item_id": 3, "description": "Pump", "quantity": 5, "unit_price": 150.0, "amount": 750.0}],
        [{"line_number": 1, "item_id": 14, "description": "Sprinkler Heads", "quantity": 40, "unit_price": 12.0, "amount": 480.0},
         {"line_number": 2, "item_id": 15, "description": "Sprinkler Pipes", "quantity": 8, "unit_price": 60.0, "amount": 480.0}],
        [{"line_number": 1, "description": "Design reference books", "quantity": 3, "unit_price": 150.0, "amount": 450.0}],
    ]

    for order, lines in zip(orders, lines_data):
        txn = Transaction(company_id=COMPANY_ID, txn_type="Purchase Order", **order)
        db.add(txn)
        db.flush()
        for line in lines:
            db.add(TransactionLine(transaction_id=txn.id, **line))
    db.flush()
    print("  Purchase Orders: seeded 3 records")


def main():
    print("Seeding Inventory & Team data...")
    db = SessionLocal()
    try:
        seed_employees(db)
        seed_contractors(db)
        seed_contractor_payments(db)
        seed_categories(db)
        seed_sales_orders(db)
        seed_item_receipts(db)
        seed_purchase_orders(db)
        db.commit()
        print("Done!")
    except Exception as e:
        db.rollback()
        print(f"Error: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
