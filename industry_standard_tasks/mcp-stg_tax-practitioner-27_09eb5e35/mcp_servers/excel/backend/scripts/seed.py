"""Master database seeder - orchestrates all seeding operations.

Run with: uv run python scripts/seed.py
Options:
  --reset    Clear existing data before seeding
"""

import argparse
import os
import sys
import traceback
from pathlib import Path

# Skip DB existence check during seeding
os.environ["SEEDING"] = "1"

# Add backend to Python path
BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import SessionLocal  # noqa: E402

# Import seeders
from scripts.seeds.seed_mock_env import seed_mock_env  # noqa: E402
from scripts.seeds.seed_real_data import seed_real_data  # noqa: E402
from scripts.seeds.seed_stock_images import seed_stock_images  # noqa: E402
from scripts.seeds.seed_qa_formulas import seed_qa_formulas  # noqa: E402
from scripts.seeds.seed_workbooks import seed_workbooks  # noqa: E402


def clear_database(db):
    """Clear all data from the database."""
    from app.models import (
        Cell,
        CellFormat,
        CellVersion,
        ColMetadata,
        Comment,
        CommentMention,
        DummyRlEnvMockTable,
        NamedRange,
        RowMetadata,
        Sheet,
        StockImage,
        User,
        Workbook,
        WorkbookLink,
        WorkbookShare,
        WorkbookVersion,
    )

    print("⚠️  Clearing existing data...")

    # Delete optional table first (in its own transaction so failure doesn't
    # roll back the rest of the clear)
    try:
        db.query(DummyRlEnvMockTable).delete()
        db.commit()
    except Exception:
        db.rollback()

    # Delete in dependency order (children first)
    db.query(StockImage).delete()
    db.query(CommentMention).delete()
    db.query(Comment).delete()
    db.query(CellVersion).delete()
    db.query(Cell).delete()
    db.query(CellFormat).delete()
    db.query(RowMetadata).delete()
    db.query(ColMetadata).delete()
    db.query(NamedRange).delete()
    db.query(WorkbookVersion).delete()
    db.query(WorkbookShare).delete()
    db.query(WorkbookLink).delete()
    db.query(Sheet).delete()
    db.query(Workbook).delete()
    db.query(User).delete()

    db.commit()
    print("    ✓ Database cleared")


def seed_all(reset: bool = False):
    """Run all seeders in correct dependency order."""

    db = SessionLocal()

    try:
        print("=" * 70)
        print("🌱 DATABASE SEEDING STARTED")
        print("=" * 70)

        if reset:
            clear_database(db)
            print()

        # Seed users and workbooks
        print("\n" + "=" * 70)
        print("📦 Seeding Users & Workbooks")
        print("=" * 70)

        seed_workbooks(db)
        db.commit()
        print("    ✓ Workbooks committed")

        # Seed QA formula test data
        try:
            print("\n" + "=" * 70)
            print("📦 Seeding QA Formula Test Data")
            print("=" * 70)
            seed_qa_formulas(db)
            db.commit()
            print("    ✓ QA formula data committed")
        except Exception as e:
            print(f"    ⚠ Skipping QA formula seed: {e}")
            traceback.print_exc()
            db.rollback()

        # Seed real-world data workbooks
        try:
            print("\n" + "=" * 70)
            print("📦 Seeding Real-World Data Workbooks")
            print("=" * 70)
            seed_real_data(db)
            db.commit()
            print("    ✓ Real data committed")
        except Exception as e:
            print(f"    ⚠ Skipping real data seed: {e}")
            traceback.print_exc()
            db.rollback()

        # Seed mock environment data (skip if table doesn't exist)
        try:
            print("\n" + "=" * 70)
            print("📦 Seeding Mock Environment Data")
            print("=" * 70)
            seed_mock_env(db)
            db.commit()
        except Exception as e:
            print(f"    ⚠ Skipping mock env seed: {e}")
            db.rollback()

        # Seed stock images
        try:
            print("\n" + "=" * 70)
            print("📦 Seeding Stock Images")
            print("=" * 70)
            seed_stock_images(db)
            db.commit()
        except Exception as e:
            print(f"    ⚠ Skipping stock images seed: {e}")
            db.rollback()

        print("\n✅ Seeding committed to database")

        # FINAL SUMMARY
        print("\n" + "=" * 70)
        print("🎉 DATABASE SEEDING COMPLETED SUCCESSFULLY!")
        print("=" * 70)
        print("\n🚀 Your database is ready for development!")
        print("=" * 70)

    except Exception as e:
        print(f"\n❌ ERROR during seeding: {e}")
        traceback.print_exc()
        db.rollback()
        raise
    finally:
        db.close()


def main():
    """Main entry point with argument parsing."""
    parser = argparse.ArgumentParser(
        description="Seed the database with sample data",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  uv run python scripts/seed.py              # Seed with sample data
  uv run python scripts/seed.py --reset      # Clear data first, then seed
        """
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Clear existing data before seeding"
    )

    args = parser.parse_args()

    seed_all(reset=args.reset)


if __name__ == "__main__":
    main()
