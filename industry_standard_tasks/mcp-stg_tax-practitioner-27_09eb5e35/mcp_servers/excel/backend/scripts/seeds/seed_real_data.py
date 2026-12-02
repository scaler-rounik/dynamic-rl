"""Orchestrate real-world data seeding from SEC Edgar, BLS, and Online Retail.

Data files are stored in frontend/public/seed/{source}/ and read during seeding.
Each seeder handles its own idempotency via deterministic UUIDs.
"""

import traceback

from scripts.seeds.seed_bls import seed_bls
from scripts.seeds.seed_online_retail import seed_online_retail
from scripts.seeds.seed_sec_edgar import seed_sec_edgar
from sqlalchemy.orm import Session


def seed_real_data(db: Session) -> None:
    """Seed all real-world data workbooks.

    Each sub-seeder is idempotent: workbooks with matching deterministic IDs
    are skipped automatically. Failures in one source do not block the rest.
    """
    print("  → Seeding real-world data workbooks...")

    sec_count: int = 0
    retail_count: int = 0
    bls_count: int = 0

    try:
        sec_count = seed_sec_edgar(db)
    except Exception as e:
        print(f"    ⚠ SEC Edgar seeding failed: {e}")
        traceback.print_exc()

    try:
        retail_count = seed_online_retail(db)
    except Exception as e:
        print(f"    ⚠ Online Retail seeding failed: {e}")
        traceback.print_exc()

    try:
        bls_count = seed_bls(db)
    except Exception as e:
        print(f"    ⚠ BLS seeding failed: {e}")
        traceback.print_exc()

    total: int = sec_count + retail_count + bls_count
    print(f"  → Total: {total} new real-data workbooks created")
