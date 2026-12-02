"""Seed the business profile, owner user, and default addresses."""

from __future__ import annotations

from app.models.account import Address, BusinessProfile, User


def seed_profile(db):
    """Seed the account profile shown on /account#basics (idempotent)."""

    print("  → Seeding Business Profile (user + addresses)...")

    db.query(User).delete()
    db.query(BusinessProfile).delete()
    db.query(Address).delete()
    db.flush()

    def make_address() -> Address:
        return Address(
            street1="100 Main Street",
            street2=None,
            city="Springfield",
            state="TN",
            zip="37902",
            country="US",
        )

    shipping = make_address()
    billing = make_address()
    db.add_all([shipping, billing])
    db.flush()

    profile = BusinessProfile(
        business_name="Acme Retail",
        federal_tax_id="00-0000000",
        default_ship_from_address_id=shipping.id,
        billing_address_id=billing.id,
    )
    db.add(profile)
    db.flush()

    db.add(
        User(
            business_profile_id=profile.id,
            first_name="Jane",
            last_name="Doe",
            email="jane.doe@example.com",
        )
    )
    db.flush()
    print("    ✓ Business profile seeded")
