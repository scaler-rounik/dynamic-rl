"""Utility functions for cell operations (A1 notation, range parsing)."""

import hashlib
import re


def col_to_letter(col: int) -> str:
    """
    Convert 0-indexed column number to letter.

    Examples:
        0 -> A
        25 -> Z
        26 -> AA
        27 -> AB
    """
    result = ""
    col += 1  # 1-indexed for calculation
    while col > 0:
        col, remainder = divmod(col - 1, 26)
        result = chr(65 + remainder) + result
    return result


def letter_to_col(letters: str) -> int:
    """
    Convert column letter to 0-indexed number.

    Examples:
        A -> 0
        Z -> 25
        AA -> 26
        AB -> 27
    """
    result = 0
    for char in letters.upper():
        result = result * 26 + (ord(char) - ord("A") + 1)
    return result - 1


def parse_cell_ref(ref: str) -> tuple[int, int]:
    """
    Parse A1 notation to (row, col) - 0-indexed.

    Args:
        ref: Cell reference in A1 notation (e.g., "A1", "BC123")

    Returns:
        Tuple of (row, col) as 0-indexed integers

    Raises:
        ValueError: If the reference format is invalid
    """
    match = re.match(r"^([A-Z]+)(\d+)$", ref.upper())
    if not match:
        raise ValueError(f"Invalid cell reference: {ref}")
    col = letter_to_col(match.group(1))
    row = int(match.group(2)) - 1  # Convert to 0-indexed
    return row, col


def to_cell_ref(row: int, col: int) -> str:
    """
    Convert (row, col) to A1 notation.

    Args:
        row: 0-indexed row number
        col: 0-indexed column number

    Returns:
        Cell reference in A1 notation (e.g., "A1")
    """
    return f"{col_to_letter(col)}{row + 1}"


def parse_range_ref(range_ref: str) -> tuple[tuple[int, int], tuple[int, int]]:
    """
    Parse range reference like "A1:C10" to ((start_row, start_col), (end_row, end_col)).

    Args:
        range_ref: Range reference in A1:B2 notation

    Returns:
        Tuple of ((start_row, start_col), (end_row, end_col))

    Raises:
        ValueError: If the range format is invalid
    """
    parts = range_ref.upper().split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid range reference: {range_ref}")
    start = parse_cell_ref(parts[0])
    end = parse_cell_ref(parts[1])
    return start, end


def calculate_content_hash(value: str | None, formula: str | None) -> str:
    """
    Calculate SHA-256 hash of cell content for deduplication.

    Args:
        value: Cell value
        formula: Cell formula

    Returns:
        SHA-256 hash string (64 characters)
    """
    content = f"v:{value or ''}|f:{formula or ''}"
    return hashlib.sha256(content.encode()).hexdigest()


def calculate_format_hash(format_data: dict) -> str:
    """
    Calculate SHA-256 hash of cell format for deduplication.

    Args:
        format_data: Dictionary containing format properties

    Returns:
        SHA-256 hash string (64 characters)
    """
    import json

    # Sort keys for consistent hashing
    content = json.dumps(format_data, sort_keys=True)
    return hashlib.sha256(content.encode()).hexdigest()
