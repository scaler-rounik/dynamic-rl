"""Utility functions and helpers for database seeding."""

import random
from datetime import datetime, timedelta, timezone
from typing import Any


def yesterday_at_local(hour: int, minute: int) -> datetime:
    """A naive-UTC datetime that displays as ``hour:minute`` *yesterday* in
    the machine's local timezone.

    Seeders previously anchored times directly in UTC (``today 20:30 UTC``),
    which for users east of UTC like IST (+5:30) renders as ``2:00 AM
    tomorrow`` in the browser. That made every seed row sort *above* real
    uploads from today in the Recent list — exactly the opposite of what we
    want, since the user expects their freshly-opened file to land on top.

    Anchoring to *yesterday* in local time + converting to UTC for storage
    guarantees that anything the user does today sorts above the seed bed,
    while still keeping the seeds in a believable "recent activity" window.
    """
    local_now = datetime.now().astimezone()
    anchored_local = (local_now - timedelta(days=1)).replace(
        hour=hour, minute=minute, second=0, microsecond=0
    )
    return anchored_local.astimezone(timezone.utc).replace(tzinfo=None)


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

