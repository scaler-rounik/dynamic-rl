"""Utility functions and helpers for database seeding."""

import random
from datetime import datetime, timedelta
from typing import Any


class SeederContext:
    """Context object to share data between seeders."""

    def __init__(self):
        # Store created entities for cross-referencing
        # Add fields as needed for your seeders
        pass


def random_date(start_days_ago: int = 365, end_days_ago: int = 0) -> datetime:
    """Generate a random datetime between start and end days ago."""
    start = datetime.utcnow() - timedelta(days=start_days_ago)
    end = datetime.utcnow() - timedelta(days=end_days_ago)
    delta = end - start
    random_days = random.randint(0, delta.days)
    random_hours = random.randint(0, 23)
    random_minutes = random.randint(0, 59)
    return start + timedelta(days=random_days, hours=random_hours, minutes=random_minutes)


def random_choice(items: list[Any]) -> Any | None:
    """Safely choose a random item from a list."""
    return random.choice(items) if items else None


def generate_snapshot_id() -> str:
    """Generate a unique snapshot ID."""
    import hashlib
    import time
    
    timestamp = str(time.time())
    random_str = str(random.randint(1000, 9999))
    combined = f"{timestamp}-{random_str}"
    return hashlib.sha256(combined.encode()).hexdigest()[:64]

