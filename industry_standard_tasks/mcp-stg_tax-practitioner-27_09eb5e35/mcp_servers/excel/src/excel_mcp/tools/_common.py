"""Shared helpers for tool modules: annotations and small argument checks."""

from __future__ import annotations

from typing import Any

from mcp.types import ToolAnnotations

from excel_mcp.errors import ExcelToolError


def read_only(title: str) -> ToolAnnotations:
    """Annotations for a tool that only retrieves or computes."""
    return ToolAnnotations(title=title, readOnlyHint=True)


def additive(title: str) -> ToolAnnotations:
    """Annotations for a write that only adds new data."""
    return ToolAnnotations(title=title, readOnlyHint=False, destructiveHint=False, openWorldHint=False)


def destructive(title: str) -> ToolAnnotations:
    """Annotations for a write that may overwrite or delete existing data."""
    return ToolAnnotations(title=title, readOnlyHint=False, destructiveHint=True, openWorldHint=False)


def require_text(value: str | None, arg: str, max_length: int | None = None) -> str:
    """Trimmed, non-empty text or an actionable error."""
    text: str = (value or "").strip()
    if not text:
        raise ExcelToolError(f"{arg}: must not be empty.")
    if max_length is not None and len(text) > max_length:
        raise ExcelToolError(f"{arg}: must be at most {max_length} characters (got {len(text)}).")
    return text


def one_based(value: int, arg: str) -> int:
    """Convert a 1-based row/column number to the 0-based index the backend stores."""
    if value < 1:
        raise ExcelToolError(f"{arg}: must be 1 or greater (rows and columns are numbered from 1).")
    return value - 1


def column_arg(value: str | int, arg: str = "column") -> int:
    """Accept a column letter ('C') or a 1-based number (3); return the 0-based index."""
    from excel_mcp.a1 import col_index

    if isinstance(value, bool):
        raise ExcelToolError(f"{arg}: expected a column letter such as 'C' or a 1-based number.")
    if isinstance(value, int):
        return one_based(value, arg)
    text: str = str(value).strip().replace("$", "")
    if text.isdigit():
        return one_based(int(text), arg)
    if text.isalpha() and len(text) <= 3:
        return col_index(text)
    raise ExcelToolError(f"{arg}: '{value}' is not a column letter (e.g. 'C') or a 1-based number.")


def compact(data: dict[str, Any]) -> dict[str, Any]:
    """Drop ``None`` values so results stay small."""
    return {key: value for key, value in data.items() if value is not None}
