"""Data validation rules (Data > Data Tools > Data Validation)."""

from __future__ import annotations

import re
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from excel_mcp.a1 import cell_a1, col_index, parse_cell, parse_range
from excel_mcp.cellcodec import input_text
from excel_mcp.editing import merge_root
from excel_mcp.errors import ExcelToolError
from excel_mcp.model import SheetModel
from excel_mcp.tools._common import destructive, read_only
from excel_mcp.validation import _parse_datetime, _parse_num, _parse_time, validate_value

AllowType = Literal["anyValue", "wholeNumber", "decimal", "list", "date", "time", "textLength", "custom"]
Operator = Literal[
    "between", "notBetween", "equalTo", "notEqualTo", "greaterThan", "lessThan",
    "greaterThanOrEqual", "lessThanOrEqual",
]
MAX_VALIDATION_CELLS: int = 5000

_CUSTOM_PATTERNS: tuple[str, ...] = (
    r"^COUNTIF\s*\(.*\)\s*[=<>!]+\s*.+$", r"^LEN\s*\(.*\)\s*[<>=!]+\s*\d+$", r"^AND\s*\(.*\)$",
    r"^OR\s*\(.*\)$", r"^NOT\s*\(.*\)$", r"^IF\s*\(.*\)$", r"^ISNUMBER\s*\(.*\)$", r"^ISTEXT\s*\(.*\)$",
    r'^LEFT\s*\(.*\)\s*=\s*".*"$', r"^EXACT\s*\(.*\)$", r"^MOD\s*\(.*\)\s*[=<>!]+\s*.+$",
    r"^WEEKDAY\s*\(.*\)\s*[<>=!]+\s*\d+$", r"^\$?[A-Z]{1,3}\$?\d+\s*[<>=!]+\s*.+$",
)
_REF_RE = re.compile(r"^\$?[A-Za-z]{1,3}\$?\d+$")


def _field_error(allow: str, operator: str, value1: str, value2: str) -> str | None:
    """Port of the modal's ``getFieldValidationError``."""
    if allow in ("anyValue", "list"):
        return None
    if allow == "custom":
        trimmed: str = value1.strip()
        if trimmed == "":
            return None
        if not trimmed.startswith("="):
            return 'Custom formula must start with "=".'
        depth: int = 0
        for ch in trimmed:
            depth += 1 if ch == "(" else -1 if ch == ")" else 0
            if depth < 0:
                return "Formula has unbalanced parentheses."
        if depth != 0:
            return "Formula has unbalanced parentheses."
        body: str = trimmed[1:].strip().upper()
        if not any(re.match(p, body, re.IGNORECASE) for p in _CUSTOM_PATTERNS):
            return (
                "This formula is not supported for data validation. Use one of the supported "
                "validation formulas (e.g., =LEN(A1)<=50, =ISNUMBER(A1), =AND(...), =OR(...))."
            )
        return None
    two: bool = operator in ("between", "notBetween")
    parsed: list[float | None] = []
    for raw in ([value1, value2] if two else [value1]):
        text: str = raw.strip()
        if text == "" or _REF_RE.match(text) or text.startswith("="):
            parsed.append(None)
            continue
        if allow in ("wholeNumber", "decimal", "textLength"):
            number = _parse_num(text)
            if number is None:
                return "Must enter a numeric value, numeric expression, or refer to a cell containing a numeric value."
            parsed.append(number)
        elif allow == "date":
            stamp = _parse_datetime(text)
            if stamp is None:
                return "Must enter a date value, date expression, or refer to a cell containing a date value."
            parsed.append(stamp)
        elif allow == "time":
            seconds = _parse_time(text)
            if seconds is None:
                return "Must enter a time value, time expression, or refer to a cell containing a time value."
            parsed.append(float(seconds))
    if two and len(parsed) == 2 and parsed[0] is not None and parsed[1] is not None and parsed[0] > parsed[1]:
        return {
            "date": "The Start date must be less than or equal to the End date.",
            "time": "The Start time must be less than or equal to the End time.",
        }.get(allow, "The Minimum must be less than or equal to the Maximum.")
    return None


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=destructive("Set Data Validation"))
    async def set_data_validation(
        sheet_id: str,
        range: str,
        allow_type: AllowType,
        operator: Operator = "between",
        value1: str | int | float = "",
        value2: str | int | float = "",
        ignore_blank: bool = True,
        in_cell_dropdown: bool = True,
        show_input_message: bool = True,
        input_title: str = "",
        input_message: str = "",
        show_error_alert: bool = True,
        error_style: Literal["blocking", "warning"] = "blocking",
        error_title: str = "",
        error_message: str = "",
    ) -> dict[str, Any]:
        """Apply a data validation rule to every cell of a range (the Data Validation dialog > Apply).

        `allow_type` and what the values mean:
        - 'wholeNumber', 'decimal', 'textLength': `operator` plus `value1` (and `value2` for
          'between' / 'notBetween'), e.g. wholeNumber between 1 and 100. Values may be numbers
          or a cell reference such as '$F$1'.
        - 'list': `value1` is the comma-separated allowed values, e.g. 'Approved,Pending,Flagged';
          `in_cell_dropdown` (default true) shows the dropdown arrow on the cell.
        - 'date': values like '2026-01-31' or '1/31/2026'. 'time': values like '9:00' or '5:30 PM'.
        - 'custom': `value1` is a formula starting with '=' that must be TRUE, written for the
          top-left cell of the range, e.g. '=COUNTIF($A:$A,A1)=1', '=LEN(A1)<=50',
          '=ISNUMBER(A1)', '=AND(A1>=1,A1<=100)'. Only the app's supported validation formula
          shapes are accepted.
        - 'anyValue': no restriction (use clear_data_validation to remove a rule).
        Error alert: `show_error_alert` with `error_style` 'blocking' (invalid entries are
        refused) or 'warning' (the user may enter them anyway), plus `error_title` /
        `error_message`. Input message: `show_input_message`, `input_title`, `input_message`.
        Existing cell values are not changed or re-checked. At most 5000 cells per call.
        """
        rect = parse_range(range)
        v1, v2 = input_text(value1), input_text(value2)
        problem = _field_error(allow_type, operator, v1, v2)
        if problem:
            raise ExcelToolError(f"value1/value2: {problem}")
        if allow_type == "list" and not v1.strip():
            raise ExcelToolError("value1: a list rule needs the comma-separated allowed values, e.g. 'Yes,No'.")
        if allow_type in ("wholeNumber", "decimal", "textLength", "date", "time") and not v1.strip():
            raise ExcelToolError(f"value1: a {allow_type} rule needs a value to compare with.")
        if rect.rows * rect.cols > MAX_VALIDATION_CELLS:
            raise ExcelToolError(f"range: too many cells ({rect.rows * rect.cols}); the limit is {MAX_VALIDATION_CELLS}.")
        rule: dict[str, Any] = {
            "allowType": allow_type, "dataOperator": operator, "value1": v1, "value2": v2,
            "ignoreBlank": ignore_blank, "inCellDropdown": in_cell_dropdown,
            "showInputMessage": show_input_message, "inputTitle": input_title, "inputMessage": input_message,
            "showErrorAlert": show_error_alert, "errorStyle": error_style,
            "errorTitle": error_title, "errorMessage": error_message,
            "originRow": rect.start_row, "originCol": rect.start_col,
        }
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        target = rect
        if allow_type == "custom":
            ref = re.search(r"\$?([A-Za-z]{1,3})\$?(\d+):\$?([A-Za-z]{1,3})\$?(\d+)", v1)
            if ref:
                from excel_mcp.a1 import Rect

                target = Rect(
                    min(int(ref.group(2)) - 1, rect.start_row), max(int(ref.group(4)) - 1, rect.end_row),
                    min(col_index(ref.group(1)), rect.start_col), max(col_index(ref.group(3)), rect.end_col),
                )
        for row, col in target.positions():
            model.touch(row, col).dv = dict(rule)
        await model.flush_cells(recalc=False)
        return {"sheet_id": sheet_id, "range": target.a1(), "cells": target.rows * target.cols, "rule": rule}

    @mcp.tool(annotations=destructive("Clear Data Validation"))
    async def clear_data_validation(sheet_id: str, range: str) -> dict[str, Any]:
        """Remove data validation rules from every cell of a range (Data Validation > Clear All).

        Cell values and formatting are kept; afterwards any value can be entered.
        """
        rect = parse_range(range)
        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        cleared: list[str] = []
        for key in [k for k in sorted(model.cells) if rect.contains(*k)]:
            cell = model.cells[key]
            if cell.dv or cell.stored_dv:
                cell.dv = None
                model.dirty.add(key)
                cleared.append(cell_a1(*key))
        await model.flush_cells(recalc=False)
        return {"sheet_id": sheet_id, "range": rect.a1(), "rules_cleared": len(cleared), "cells": cleared[:200]}

    @mcp.tool(annotations=read_only("Check Cell Input"))
    async def check_cell_input(sheet_id: str, cell: str, value: str | int | float | bool) -> dict[str, Any]:
        """Check, without writing anything, whether a value would pass a cell's data validation rule.

        Reports what the app would do if a user typed `value` into the cell: accept it,
        show the blocking error alert (Retry / Cancel - the value is refused), or show the
        warning alert (Yes / No - the value can still be entered). Use set_cell_value to
        actually enter a value; it enforces the same rule.
        """
        row, col = parse_cell(cell)
        model = await SheetModel.load(sheet_id)
        row, col = merge_root(model, row, col)
        target = model.get(row, col)
        rule: dict[str, Any] | None = target.dv if target else None
        if not rule or rule.get("allowType") in (None, "anyValue"):
            return {"sheet_id": sheet_id, "cell": cell_a1(row, col), "has_rule": False, "valid": True,
                    "outcome": "accepted"}
        valid, message = await validate_value(model, row, col, input_text(value))
        style: str = str(rule.get("errorStyle") or "")
        shown: bool = bool(rule.get("showErrorAlert"))
        if valid:
            outcome = "accepted"
        elif style == "blocking":
            outcome = "blocked: error alert shown (Retry / Cancel)" if shown else "blocked: value silently reverted"
        else:
            outcome = "warning alert shown (Yes enters the value)" if shown else "accepted without alert"
        return {
            "sheet_id": sheet_id, "cell": cell_a1(row, col), "has_rule": True, "valid": valid,
            "outcome": outcome, "show_error_alert": shown, "error_style": style,
            "error_title": rule.get("errorTitle") or None, "error_message": message, "rule": rule,
        }
