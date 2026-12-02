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

from app.db.session import SessionLocal


def clear_database(db):
    """Clear all data from seed-tracked tables. Skips tables that do not exist (e.g. migrations not run)."""
    from app.models import (
        AutoReply,
        BroadcastList,
        BroadcastListMember,
        BusinessProfile,
        ChannelInfo,
        ChannelPost,
        Chat,
        ChatLabel,
        Collection,
        CollectionProduct,
        Contact,
        DummyRlEnvMockTable,
        GroupInfo,
        GroupMember,
        InteractiveMessage,
        Label,
        Message,
        MessageMedia,
        MessageReaction,
        MessageText,
        Product,
        QuickReply,
        Status,
        StatusPrivacy,
        StatusView,
        User,
        UserPreferences,
    )
    from sqlalchemy.exc import OperationalError

    print("⚠️  Clearing existing data...")

    # Child-first order so FKs are satisfied as we delete.
    tables_to_clear = [
        BroadcastListMember,
        BroadcastList,
        StatusPrivacy,
        StatusView,
        Status,
        ChannelPost,
        InteractiveMessage,
        MessageReaction,
        MessageMedia,
        MessageText,
        Message,
        ChatLabel,
        ChannelInfo,
        GroupMember,
        GroupInfo,
        Chat,
        CollectionProduct,
        Collection,
        Product,
        AutoReply,
        QuickReply,
        Label,
        Contact,
        UserPreferences,
        BusinessProfile,
        User,
        DummyRlEnvMockTable,
    ]
    for model in tables_to_clear:
        try:
            db.query(model).delete()
        except OperationalError as e:
            if "no such table" in str(e).lower():
                print(f"    ⚠ Skipping {model.__tablename__} (table does not exist; run migrations first)")
            else:
                raise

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

        from scripts.seeds.seed_whatsapp import seed_whatsapp

        seed_whatsapp(db)

        db.commit()
        print("\n✅ Seeding committed to database")
        
        # FINAL SUMMARY
        print("\n" + "=" * 70)
        print("🎉 DATABASE SEEDING COMPLETED SUCCESSFULLY!")
        print("=" * 70)
        print("\n🚀 Your database is ready for development!")
        print("=" * 70)
        
    except Exception as e:
        print(f"\n❌ ERROR during seeding: {e}")
        import traceback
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

