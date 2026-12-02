"""Utilities for encoding/decoding IDs to MS Word-style format."""

import base64
import struct


def encode_folder_id(folder_id: int | str | None) -> str:
    """
    Encode a folder ID to MS Word-style format (16 characters).

    Args:
        folder_id: Database folder ID (int) or 'root' for top-level

    Returns:
        16-character base64 string
    """
    if folder_id is None or folder_id == "root":
        # Use a special marker for root
        data = b"\x00" * 8  # 8 zero bytes for root
    else:
        # Convert integer ID to 8 bytes (big-endian)
        data = struct.pack(">Q", int(folder_id))

    # Encode to base64 (8 bytes -> 12 base64 chars, padded to 16)
    encoded = base64.urlsafe_b64encode(data).decode("ascii")
    # Pad to 16 characters
    return encoded.ljust(16, "A")[:16]


def encode_document_id(document_id: int) -> str:
    """
    Encode a document ID to MS Word-style format (47 characters).

    Args:
        document_id: Database document ID

    Returns:
        47-character base64 string
    """
    # Convert integer ID to bytes (8 bytes)
    id_bytes = struct.pack(">Q", document_id)

    # Add padding to reach exactly 35 bytes (which encodes to 47 base64 chars with padding)
    # 35 bytes * 4/3 = 46.67, rounded up with padding = 48, but we'll trim to 47
    # Actually, let's use 36 bytes to get clean 48 chars, then trim to 47
    padding = b"MSWORD_DOC_ID_PADDING_XYZ_12"[:28]  # 8 + 28 = 36 bytes
    data = id_bytes + padding

    # Encode to base64
    encoded = base64.urlsafe_b64encode(data).decode("ascii")

    # Trim to exactly 47 characters
    return encoded[:47]


def decode_folder_id(encoded_id: str) -> int | None:
    """
    Decode a MS Word-style folder ID back to database ID.

    Args:
        encoded_id: 16-character encoded folder ID

    Returns:
        Database folder ID or None for root
    """
    try:
        # Remove padding and decode
        encoded_clean = encoded_id.rstrip("A")
        if not encoded_clean or encoded_clean == "AAAAAAAAAAA":
            # Root folder
            return None

        # Decode from base64
        data = base64.urlsafe_b64decode(encoded_clean + "==")  # Add padding if needed

        # Check if it's all zeros (root folder)
        if data == b"\x00" * 8:
            return None

        # Unpack the integer
        folder_id = struct.unpack(">Q", data[:8])[0]
        return folder_id
    except Exception:
        return None


def decode_document_id(encoded_id: str) -> int | None:
    """
    Decode a MS Word-style document ID back to database ID.

    Args:
        encoded_id: 47-character encoded document ID

    Returns:
        Database document ID or None if invalid
    """
    try:
        # Decode from base64
        data = base64.urlsafe_b64decode(encoded_id + "=")  # Add padding if needed

        # Extract the first 8 bytes (the actual ID)
        document_id = struct.unpack(">Q", data[:8])[0]
        return document_id
    except Exception:
        return None


def create_shareable_url_path(folder_id: int | str | None, document_id: int, token: str) -> str:
    """
    Create a complete MS Word-style shareable URL path.

    Args:
        folder_id: Database folder ID or 'root'
        document_id: Database document ID
        token: Access token from the database

    Returns:
        URL path in format: /w/c/{folder_id}/{document_id}?e={token}
    """
    encoded_folder = encode_folder_id(folder_id)
    encoded_doc = encode_document_id(document_id)

    # Use first 6 characters of token for the URL (MS Word style)
    # But we'll validate using the full token on the backend
    short_token = token[:6] if len(token) > 6 else token

    return f"/w/c/{encoded_folder}/{encoded_doc}?e={short_token}"
