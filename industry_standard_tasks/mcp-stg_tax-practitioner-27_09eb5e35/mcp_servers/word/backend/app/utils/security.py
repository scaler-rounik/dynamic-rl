"""Security utilities for password hashing and authentication."""

import bcrypt


def hash_password(password: str) -> str:
    """
    Hash a password using bcrypt.

    Args:
        password: Plain text password to hash

    Returns:
        Hashed password string

    Note:
        Bcrypt has a maximum password length of 72 bytes.
        Passwords longer than this will be truncated.
    """
    # Encode password to bytes (bcrypt requires bytes)
    password_bytes = password.encode("utf-8")

    # Truncate to 72 bytes if necessary (bcrypt limitation)
    if len(password_bytes) > 72:
        password_bytes = password_bytes[:72]

    # Generate salt and hash password
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password_bytes, salt)

    # Return as string for database storage
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str | None) -> bool:
    """
    Verify a password against its hash.

    Args:
        plain_password: Plain text password to verify
        hashed_password: Hashed password to verify against (can be None)

    Returns:
        True if password matches, False otherwise
    """
    # If no hash exists, password cannot be verified
    if not hashed_password:
        return False

    try:
        # Encode inputs to bytes
        password_bytes = plain_password.encode("utf-8")

        # Truncate to 72 bytes if necessary (same as hashing)
        if len(password_bytes) > 72:
            password_bytes = password_bytes[:72]

        hashed_bytes = hashed_password.encode("utf-8")

        # Verify password
        return bcrypt.checkpw(password_bytes, hashed_bytes)
    except (ValueError, AttributeError):
        # Invalid hash format or other bcrypt error
        return False
