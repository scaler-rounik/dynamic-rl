"""Utilities for generating random IDs."""

import random
from typing import Callable


def generate_random_id(length: int = 8) -> int:
    """
    Generate a random integer ID of specified length.

    Args:
        length: Number of digits (default 8)

    Returns:
        Random integer between 10^(length-1) and 10^length - 1
    """
    min_val = 10 ** (length - 1)
    max_val = (10**length) - 1
    return random.randint(min_val, max_val)


def generate_unique_id(
    check_exists: Callable[[int], bool], length: int = 8, max_attempts: int = 10
) -> int:
    """
    Generate a unique random ID by checking against a verification function.

    Args:
        check_exists: Function that takes an ID and returns True if it exists
        length: Number of digits
        max_attempts: Maximum number of attempts to generate a unique ID

    Returns:
        Unique random integer ID

    Raises:
        ValueError: If unable to generate a unique ID after max_attempts
    """
    for _ in range(max_attempts):
        new_id = generate_random_id(length)
        if not check_exists(new_id):
            return new_id

    raise ValueError(f"Unable to generate unique ID after {max_attempts} attempts")
