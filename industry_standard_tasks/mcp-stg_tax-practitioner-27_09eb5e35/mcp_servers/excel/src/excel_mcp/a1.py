"""A1-notation helpers (0-indexed rows/cols internally, as the backend stores them)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from excel_mcp.errors import ExcelToolError

_CELL_RE = re.compile(r"^\$?([A-Za-z]{1,3})\$?(\d+)$")
_RANGE_RE = re.compile(r"^\$?([A-Za-z]{1,3})\$?(\d+):\$?([A-Za-z]{1,3})\$?(\d+)$")


@dataclass(frozen=True)
class Rect:
    """Inclusive 0-indexed rectangle."""

    start_row: int
    end_row: int
    start_col: int
    end_col: int

    @property
    def rows(self) -> int:
        return self.end_row - self.start_row + 1

    @property
    def cols(self) -> int:
        return self.end_col - self.start_col + 1

    def contains(self, row: int, col: int) -> bool:
        return self.start_row <= row <= self.end_row and self.start_col <= col <= self.end_col

    def overlaps(self, other: "Rect") -> bool:
        return (
            self.start_row <= other.end_row and self.end_row >= other.start_row
            and self.start_col <= other.end_col and self.end_col >= other.start_col
        )

    def a1(self) -> str:
        """Same output as the frontend's ``getRangeA1Notation`` (single cell collapses)."""
        start: str = cell_a1(self.start_row, self.start_col)
        end: str = cell_a1(self.end_row, self.end_col)
        return start if start == end else f"{start}:{end}"

    def a1_range(self) -> str:
        """Always ``A1:B2`` form, even for a single cell."""
        return f"{cell_a1(self.start_row, self.start_col)}:{cell_a1(self.end_row, self.end_col)}"

    def positions(self) -> list[tuple[int, int]]:
        """Every ``(row, col)`` of the rectangle, row by row."""
        return [
            (row, col)
            for row in range(self.start_row, self.end_row + 1)
            for col in range(self.start_col, self.end_col + 1)
        ]

    def as_selection(self) -> dict[str, int]:
        """Frontend ``SelectionRange`` object."""
        return {
            "startRow": self.start_row, "endRow": self.end_row,
            "startCol": self.start_col, "endCol": self.end_col,
        }


def col_letter(col: int) -> str:
    result: str = ""
    n: int = col + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


def col_index(letters: str) -> int:
    result: int = 0
    for ch in letters.upper():
        result = result * 26 + (ord(ch) - 64)
    return result - 1


def cell_a1(row: int, col: int) -> str:
    return f"{col_letter(col)}{row + 1}"


def strip_ref(ref: str) -> str:
    """Mirror the frontend ``normalizeRef``: drop ``Sheet!`` prefix, ``$`` signs, upper-case."""
    cleaned: str = ref.strip()
    if cleaned.startswith("="):
        cleaned = cleaned[1:]
    bang: int = cleaned.rfind("!")
    if bang != -1:
        cleaned = cleaned[bang + 1:]
    return cleaned.replace("$", "").upper()


def parse_cell(ref: str, arg: str = "cell") -> tuple[int, int]:
    """Parse ``B3`` / ``$B$3`` into 0-indexed ``(row, col)``."""
    if not isinstance(ref, str) or not ref.strip():
        raise ExcelToolError(f"{arg}: expected a cell reference in A1 notation such as 'B3'.")
    match = _CELL_RE.match(strip_ref(ref))
    if not match:
        raise ExcelToolError(f"{arg}: '{ref}' is not a cell reference in A1 notation (example: 'B3').")
    row: int = int(match.group(2)) - 1
    if row < 0:
        raise ExcelToolError(f"{arg}: '{ref}' has row 0; rows start at 1.")
    return row, col_index(match.group(1))


def parse_range(ref: str, arg: str = "range") -> Rect:
    """Parse ``A1:C5`` or a single cell ``B2`` into a normalised :class:`Rect`."""
    if not isinstance(ref, str) or not ref.strip():
        raise ExcelToolError(f"{arg}: expected a range in A1 notation such as 'A1:C5'.")
    cleaned: str = strip_ref(ref)
    match = _RANGE_RE.match(cleaned)
    if match:
        r1, r2 = int(match.group(2)) - 1, int(match.group(4)) - 1
        c1, c2 = col_index(match.group(1)), col_index(match.group(3))
        if r1 < 0 or r2 < 0:
            raise ExcelToolError(f"{arg}: '{ref}' has row 0; rows start at 1.")
        return Rect(min(r1, r2), max(r1, r2), min(c1, c2), max(c1, c2))
    single = _CELL_RE.match(cleaned)
    if single:
        row, col = parse_cell(cleaned, arg)
        return Rect(row, row, col, col)
    raise ExcelToolError(
        f"{arg}: '{ref}' is not a range in A1 notation (examples: 'A1:C5', 'B2')."
    )


def try_parse_range(ref: str | None) -> Rect | None:
    if not ref:
        return None
    try:
        return parse_range(ref)
    except ExcelToolError:
        return None
