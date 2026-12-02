"""Seed default user and workbooks for the spreadsheet application."""

from app.models import Sheet, User, Workbook
from scripts.seeds.seed_common import deterministic_id, next_seed_timestamp


def seed_workbooks(db) -> None:  # type: ignore[no-untyped-def]
    """Seed the default user (id=1) and two sample workbooks with Sheet1 each."""

    print("  → Seeding Users...")

    # Check if default user exists
    existing_user = db.query(User).filter(User.id == 1).first()
    if not existing_user:
        user = User(
            id=1,
            email="ankur@example.com",
            name="Ankur Kalita",
            avatar_url=None,
        )
        db.add(user)
        db.flush()
        print("    ✓ Created default user: Ankur Kalita (id=1)")
    else:
        print("    ✓ Default user already exists")

    print("  → Seeding Workbooks...")

    wb1_id = deterministic_id("workbook", "default", "Book")
    existing = db.query(Workbook).filter(Workbook.id == wb1_id).first()
    if existing:
        print("    ✓ Default workbooks already exist, skipping")
        return

    # Workbook 1: "Book"
    ts1 = next_seed_timestamp()
    wb1 = Workbook(
        id=wb1_id,
        title="Book",
        owner_id=1,
        created_at=ts1,
        updated_at=ts1,
        last_accessed_at=ts1,
    )
    db.add(wb1)
    db.flush()

    sheet1_id = deterministic_id("sheet", "default", "Book", "Sheet1")
    sheet1 = Sheet(
        id=sheet1_id,
        workbook_id=wb1.id,
        name="Sheet1",
        sheet_index=0,
    )
    db.add(sheet1)
    db.flush()

    wb1.active_sheet_id = sheet1.id

    # Workbook 2: "Budget 2024"
    wb2_id = deterministic_id("workbook", "default", "Budget 2024")
    ts2 = next_seed_timestamp()
    wb2 = Workbook(
        id=wb2_id,
        title="Budget 2024",
        owner_id=1,
        created_at=ts2,
        updated_at=ts2,
        last_accessed_at=ts2,
    )
    db.add(wb2)
    db.flush()

    sheet2_id = deterministic_id("sheet", "default", "Budget 2024", "Sheet1")
    sheet2 = Sheet(
        id=sheet2_id,
        workbook_id=wb2.id,
        name="Sheet1",
        sheet_index=0,
    )
    db.add(sheet2)
    db.flush()

    wb2.active_sheet_id = sheet2.id

    db.flush()
    print(f"    ✓ Created 2 workbooks: '{wb1.title}' (id={wb1.id}), '{wb2.title}' (id={wb2.id})")
