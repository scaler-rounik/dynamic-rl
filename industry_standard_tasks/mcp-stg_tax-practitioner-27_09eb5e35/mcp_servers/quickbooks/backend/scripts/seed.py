"""Master database seeder - orchestrates all seeding operations.

Run with: uv run python scripts/seed.py
Options:
  --reset    Clear existing data before seeding
"""

import argparse
import sys
from pathlib import Path

# Add backend to Python path
BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

def clear_database(db):  # type: ignore[no-untyped-def]
    """Clear all data from seed-tracked tables. Skips tables that do not exist."""
    from app.models import DummyRlEnvMockTable
    from app.models.account import Account
    from app.models.bank_transaction import BankTransaction
    from app.models.company import Company
    from app.models.credit_memo import CreditMemo, CreditMemoLine
    from app.models.customer import Customer
    from app.models.employee import Employee
    from app.models.item import Item
    from app.models.payment_method import PaymentMethod
    from app.models.refund_receipt import RefundReceipt, RefundReceiptLine
    from app.models.time_activity import TimeActivity
    from app.models.transaction import Transaction, TransactionLine
    from app.models.vendor import Vendor
    from sqlalchemy.exc import OperationalError

    print("  Clearing existing data...")

    tables_to_clear = [
        BankTransaction,
        CreditMemoLine,
        RefundReceiptLine,
        CreditMemo,
        RefundReceipt,
        TimeActivity,
        TransactionLine,
        Transaction,
        Item,
        Employee,
        Customer,
        Vendor,
        Account,
        PaymentMethod,
        Company,
        DummyRlEnvMockTable,
    ]
    for model in tables_to_clear:
        try:
            deleted = db.query(model).delete()
            if deleted:
                print(f"    Cleared {deleted} rows from {model.__tablename__}")
        except OperationalError as e:
            if "no such table" in str(e).lower():
                print(
                    f"    Skipping {model.__tablename__} "
                    "(table does not exist; run migrations first)"
                )
            else:
                raise

    db.commit()
    print("    Database cleared")


def seed_all(reset: bool = False) -> None:
    """Run all seeders in correct dependency order."""
    from app.db.session import SessionLocal
    from scripts.seeds.quickbooks_seed import run_quickbooks_seed

    db = SessionLocal()

    try:
        print("=" * 70)
        print("DATABASE SEEDING STARTED")
        print("=" * 70)

        if reset:
            clear_database(db)
            print()

        run_quickbooks_seed(db)

        from scripts.seeds.mileage_seeder import seed_mileage
        from scripts.seeds.quickbooks_seed import DEFAULT_COMPANY_ID as _COMPANY_ID
        from scripts.seeds.seed_inventory_team import (
            seed_categories,
            seed_contractor_payments,
            seed_contractors,
            seed_employees,
            seed_item_receipts,
            seed_purchase_orders,
            seed_sales_orders,
        )

        print("\n  Seeding Mileage data...")
        seed_mileage(db, _COMPANY_ID)
        db.commit()

        print("\n  Seeding Inventory & Team data...")
        seed_employees(db)
        seed_contractors(db)
        seed_contractor_payments(db)
        seed_categories(db)
        seed_sales_orders(db)
        seed_item_receipts(db)
        seed_purchase_orders(db)
        db.commit()

        from scripts.seeds.seed_mcp_documents import seed_mcp_documents

        print("\n  Seeding credit memos, refund receipts, and time activities...")
        seed_mcp_documents(db, _COMPANY_ID)
        db.commit()

        from scripts.seeds.seed_mcp_coverage import seed_mcp_coverage

        print("\n  Seeding rows that exercise optional fields...")
        print(f"    added {seed_mcp_coverage(db, _COMPANY_ID)} row(s)")
        db.commit()

        from scripts.seeds.seed_mcp_addresses import seed_mcp_addresses

        print("\n  Seeding addressed customers and vendors...")
        added = seed_mcp_addresses(db, _COMPANY_ID)
        print(f"    added {added} row(s)")
        db.commit()

        # Runs outside run_quickbooks_seed (which short-circuits once
        # transactions exist) so the ledger fix-ups are applied on both a fresh
        # reset and an already-seeded database. Every step is idempotent.
        from scripts.seeds.accrual_seeder import run_accrual_seed
        from scripts.seeds.quickbooks_seed import DEFAULT_COMPANY_ID

        print("\n  Seeding accrual ledger rows...")
        run_accrual_seed(db, DEFAULT_COMPANY_ID)

        # Must follow run_accrual_seed: it is the step that posts the open
        # invoice/bill register rows this one gives a contra side to.
        from scripts.seeds.double_entry_seeder import run_double_entry_seed

        print("\n  Repairing double-entry postings...")
        run_double_entry_seed(db, DEFAULT_COMPANY_ID)

        print("\n  Seeding committed to database")

        # FINAL SUMMARY
        print("\n" + "=" * 70)
        print("DATABASE SEEDING COMPLETED SUCCESSFULLY!")
        print("=" * 70)
        print("\n  Your database is ready for development!")
        print("=" * 70)

    except Exception as e:
        print(f"\n  ERROR during seeding: {e}")
        import traceback

        traceback.print_exc()
        db.rollback()
        raise
    finally:
        db.close()


def main() -> None:
    """Main entry point with argument parsing."""
    parser = argparse.ArgumentParser(
        description="Seed the database with sample data",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  uv run python scripts/seed.py              # Seed with sample data
  uv run python scripts/seed.py --reset      # Clear data first, then seed
        """,
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Clear existing data before seeding",
    )

    args = parser.parse_args()

    seed_all(reset=args.reset)


if __name__ == "__main__":
    main()
