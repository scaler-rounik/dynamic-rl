#!/usr/bin/env python3
"""
Script to rehash existing plain-text passwords in the database.

This script is needed if you have users created before password hashing was implemented.
It will detect plain-text passwords and rehash them using bcrypt.

Usage:
    cd backend
    uv run python scripts/rehash_passwords.py
"""

import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import SessionLocal
from app.models.user import User
from app.utils.security import hash_password


def is_bcrypt_hash(password_hash: str) -> bool:
    """Check if a string is a valid bcrypt hash."""
    # Bcrypt hashes start with $2a$, $2b$, or $2y$ and are 60 characters long
    return (
        password_hash.startswith(('$2a$', '$2b$', '$2y$')) 
        and len(password_hash) == 60
    )


def rehash_passwords():
    """Rehash all plain-text passwords in the database."""
    db = SessionLocal()
    try:
        # Get all users
        users = db.query(User).all()
        
        rehashed_count = 0
        skipped_count = 0
        no_password_count = 0
        
        for user in users:
            if not user.password_hash:
                print(f"⚠️  User {user.email} (ID: {user.id}) has no password - skipping")
                no_password_count += 1
                continue
            
            # Check if password is already hashed
            if is_bcrypt_hash(user.password_hash):
                print(f"✅ User {user.email} (ID: {user.id}) already has hashed password - skipping")
                skipped_count += 1
                continue
            
            # Password is plain text - rehash it
            print(f"🔄 Rehashing password for user {user.email} (ID: {user.id})...")
            plain_password = user.password_hash  # This is actually plain text
            user.password_hash = hash_password(plain_password)
            rehashed_count += 1
        
        # Commit all changes
        if rehashed_count > 0:
            db.commit()
            print(f"\n✅ Successfully rehashed {rehashed_count} password(s)")
        
        # Summary
        print(f"\n📊 Summary:")
        print(f"   - Rehashed: {rehashed_count}")
        print(f"   - Already hashed: {skipped_count}")
        print(f"   - No password: {no_password_count}")
        print(f"   - Total users: {len(users)}")
        
    except Exception as e:
        db.rollback()
        print(f"\n❌ Error: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    print("🔐 Password Rehashing Script")
    print("=" * 50)
    print()
    
    rehash_passwords()
    
    print()
    print("=" * 50)
    print("✅ Done!")

