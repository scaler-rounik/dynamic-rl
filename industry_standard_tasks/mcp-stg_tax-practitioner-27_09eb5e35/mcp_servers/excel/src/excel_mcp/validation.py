"""Data-validation checking - a port of the workbook store's ``validateCellValue``.

The UI enforces validation rules in the browser when a value is committed (there is no
backend call). To give the same outcome through MCP, cell-writing tools run this check
before sending the value, and apply the same alert semantics (see ``enforce``).
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from excel_mcp.cellcodec import value_to_text
from excel_mcp.errors import ExcelToolError
from excel_mcp.formula import (
    FormulaError,
    FormulaSyntaxError,
    RangeValue,
    UnsupportedFormula,
    evaluate,
    parse_formula,
)
from excel_mcp.formula.fn_helpers import _parse_date, _serial
from excel_mcp.model import SheetModel

ALLOW_TYPES: tuple[str, ...] = (
    "anyValue", "wholeNumber", "decimal", "list", "date", "time", "textLength", "custom",
)
OPERATORS: tuple[str, ...] = (
    "between", "notBetween", "equalTo", "notEqualTo", "greaterThan", "lessThan",
    "greaterThanOrEqual", "lessThanOrEqual",
)

_NUM_RE = re.compile(r"^-?(\d+\.?\d*|\.\d+)$")
_CELL_REF_RE = re.compile(r"^\$?([A-Za-z]{1,3})\$?(\d+)$")
_DATE_FUNCS_RE = re.compile(r"\b(TODAY|NOW|DATE|EDATE|EOMONTH|DATEVALUE|WEEKDAY|YEAR|MONTH|DAY)\b")


def _parse_num(text: str) -> float | None:
    trimmed: str = text.strip()
    if trimmed == "" or not _NUM_RE.match(trimmed):
        return None
    return float(trimmed)


def _parse_time(text: str) -> int | None:
    trimmed: str = text.strip()
    ampm = re.match(r"^(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?\s*(AM|PM|a\.?m\.?|p\.?m\.?)$", trimmed, re.IGNORECASE)
    if ampm:
        hours, minutes = int(ampm.group(1)), int(ampm.group(2))
        seconds: int = int(ampm.group(3)) if ampm.group(3) else 0
        if hours < 1 or hours > 12 or minutes > 59 or seconds > 59:
            return None
        is_pm: bool = ampm.group(4).lower().startswith("p")
        hours24: int = (12 if is_pm else 0) if hours == 12 else (hours + 12 if is_pm else hours)
        return hours24 * 3600 + minutes * 60 + seconds
    plain = re.match(r"^(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?$", trimmed)
    if plain:
        hours, minutes = int(plain.group(1)), int(plain.group(2))
        seconds = int(plain.group(3)) if plain.group(3) else 0
        minutes += seconds // 60
        seconds %= 60
        hours += minutes // 60
        minutes %= 60
        return (hours % 24) * 3600 + minutes * 60 + seconds
    return None


def _parse_datetime(text: str) -> float | None:
    """Timestamp for a date string (stand-in for JavaScript's ``new Date(value)``)."""
    trimmed: str = text.strip()
    if not trimmed:
        return None
    parsed = _parse_date(trimmed)
    if parsed is not None:
        return datetime(parsed.year, parsed.month, parsed.day).timestamp()
    try:
        return datetime.fromisoformat(trimmed.replace("Z", "+00:00")).timestamp()
    except ValueError:
        pass
    if re.fullmatch(r"-?\d+(\.\d+)?", trimmed):
        return float(trimmed) / 1000.0
    return None


def _check(op: str, value: float, low: float | None, high: float | None) -> bool:
    if low is None:
        return False
    if op == "between":
        return high is not None and low <= value <= high
    if op == "notBetween":
        return high is not None and (value < low or value > high)
    return {
        "equalTo": value == low, "notEqualTo": value != low, "greaterThan": value > low,
        "lessThan": value < low, "greaterThanOrEqual": value >= low, "lessThanOrEqual": value <= low,
    }.get(op, True)


def _constraint(op: str, kind: str, v1: str, v2: str) -> str:
    return {
        "between": f"This cell must contain {kind} between {v1} and {v2}.",
        "notBetween": f"This cell must contain {kind} that is not between {v1} and {v2}.",
        "equalTo": f"This cell must contain {kind} equal to {v1}.",
        "notEqualTo": f"This cell must contain {kind} not equal to {v1}.",
        "greaterThan": f"This cell must contain {kind} greater than {v1}.",
        "lessThan": f"This cell must contain {kind} less than {v1}.",
        "greaterThanOrEqual": f"This cell must contain {kind} greater than or equal to {v1}.",
        "lessThanOrEqual": f"This cell must contain {kind} less than or equal to {v1}.",
    }.get(op, "The value you entered is not valid.")


def _rewrite_custom(formula: str) -> str:
    """The same auto-conversions the UI applies before evaluating a custom rule."""
    formula = re.sub(r"^=(UPPER|LOWER|PROPER|TRIM)\(([^)]+)\)=(\2)$", r"=EXACT(\1(\2),\3)", formula, flags=re.IGNORECASE)
    formula = re.sub(r"^=([A-Z$]+\d+)=(UPPER|LOWER|PROPER|TRIM)\(\1\)$", r"=EXACT(\2(\1),\1)", formula, flags=re.IGNORECASE)
    formula = re.sub(
        r'^=(LEFT|RIGHT|MID)\(([^)]+(?:\([^)]*\))?[^)]*)\)="([^"]*)"$', r'=EXACT(\1(\2),"\3")', formula, flags=re.IGNORECASE)
    formula = re.sub(
        r'^="([^"]*)"=(LEFT|RIGHT|MID)\(([^)]+(?:\([^)]*\))?[^)]*)\)$', r'=EXACT(\2(\3),"\1")', formula, flags=re.IGNORECASE)
    formula = re.sub(r"^=LEN\(([^)]+)\)=LEN\(TRIM\(\1\)\)$", r"=EXACT(LEN(\1),LEN(TRIM(\1)))", formula, flags=re.IGNORECASE)
    numeric = re.match(r"^=(\$?[A-Z]{1,3}\$?\d+)\s*(>=|<=|<>|>|<|=)\s*(-?\d+(?:\.\d+)?)\s*$", formula, re.IGNORECASE)
    if numeric:
        ref, op, num = numeric.groups()
        formula = f"=AND(ISNUMBER({ref}),{ref}{op}{num})"
    mod = re.match(
        r"^=MOD\((\$?[A-Z]{1,3}\$?\d+)\s*,\s*(-?\d+(?:\.\d+)?)\)\s*(>=|<=|<>|=|>|<)\s*(-?\d+(?:\.\d+)?)\s*$",
        formula, re.IGNORECASE)
    if mod:
        ref, divisor, op, num = mod.groups()
        formula = f"=AND(ISNUMBER({ref}),MOD({ref},{divisor}){op}{num})"
    return formula


async def validate_value(model: SheetModel, row: int, col: int, value: str) -> tuple[bool, str | None]:
    """Return ``(valid, error_message)`` for typing ``value`` into ``(row, col)``."""
    cell = model.get(row, col)
    rule: dict[str, Any] | None = cell.dv if cell else None
    if not rule or rule.get("allowType") in (None, "anyValue"):
        return True, None
    allow: str = str(rule.get("allowType"))
    op: str = str(rule.get("dataOperator") or "between")
    value1, value2 = str(rule.get("value1") or ""), str(rule.get("value2") or "")
    if rule.get("ignoreBlank") and value.strip() == "" and allow != "custom":
        return True, None

    def resolve(text: str) -> str:
        trimmed: str = text.strip()
        ref = _CELL_REF_RE.match(trimmed)
        if ref:
            col_idx: int = 0
            for ch in ref.group(1).upper():
                col_idx = col_idx * 26 + (ord(ch) - 64)
            target = model.get(int(ref.group(2)) - 1, col_idx - 1)
            return "" if target is None else value_to_text(target.v)
        return trimmed

    r1, r2 = resolve(value1), resolve(value2)
    d1: str = value1 if value1.startswith("=") else r1
    d2: str = value2 if value2.startswith("=") else r2
    custom_msg: str = str(rule.get("errorMessage") or "")
    valid: bool = True
    message: str = custom_msg or "The value you entered is not valid."

    if allow in ("wholeNumber", "decimal"):
        kind: str = "a whole number" if allow == "wholeNumber" else "a decimal number"
        number = _parse_num(value)
        if number is None or (allow == "wholeNumber" and number != int(number)):
            valid = False
        else:
            valid = _check(op, number, _parse_num(r1), _parse_num(r2))
        if not valid:
            message = custom_msg or _constraint(op, kind, d1, d2)
    elif allow == "list":
        items = [part.strip().lower() for part in r1.split(",")]
        valid = value.strip().lower() in items
        if not valid:
            message = custom_msg or "The value is not in the list of allowed values."
    elif allow == "date":
        stamp = _parse_datetime(value)
        if stamp is None:
            valid, message = False, custom_msg or "Please enter a valid date."
        else:
            low, high = _parse_datetime(r1), _parse_datetime(r2)
            valid = _check(op, stamp, low, high) if low is not None else False
    elif allow == "time":
        seconds = _parse_time(value)
        if seconds is None:
            valid, message = False, custom_msg or "Please enter a valid time."
        else:
            valid = _check(op, float(seconds), float(_parse_time(r1) or 0), float(_parse_time(r2) or 0))
    elif allow == "textLength":
        valid = _check(op, float(len(value)), _parse_num(r1), _parse_num(r2))
        if not valid:
            message = custom_msg or _constraint(op, "text with a length", d1, d2)
    elif allow == "custom":
        if value1.strip().startswith("="):
            formula: str = _rewrite_custom(value1)
            valid = await _eval_custom(model, rule, formula, row, col, value)
            if not valid:
                message = custom_msg or f"This cell must contain a value according to the formula: {formula}."
    return valid, (None if valid else message)


async def _eval_custom(
    model: SheetModel, rule: dict[str, Any], formula: str, row: int, col: int, value: str,
) -> bool:
    trimmed: str = value.strip()
    candidate: Any
    if value == "":
        candidate = ""
    elif trimmed.upper() in ("TRUE", "FALSE"):
        candidate = trimmed.upper() == "TRUE"
    else:
        candidate = value
        try:
            number: float = float(trimmed)
            from excel_mcp.cellcodec import js_number_str

            if trimmed == js_number_str(number):
                candidate = number
        except ValueError:
            if _DATE_FUNCS_RE.search(formula.upper()) and not re.fullmatch(r"-?\d+(\.\d+)?", trimmed):
                parsed = _parse_date(trimmed)
                if parsed is not None:
                    candidate = _serial(parsed)
    try:
        ast = parse_formula(formula)
    except FormulaSyntaxError:
        return False
    base = await model._prepare_context([ast])  # noqa: SLF001 - same package
    inner = base.get_cell

    def get_cell(sheet: str | None, r: int, c: int) -> Any:
        if (sheet is None or sheet.lower() == model.name.lower()) and (r, c) == (row, col):
            return candidate
        return inner(sheet, r, c)

    base.get_cell = get_cell
    base.row_offset = row - int(rule.get("originRow") or 0)
    base.col_offset = col - int(rule.get("originCol") or 0)
    try:
        result: Any = evaluate(ast, base)
    except UnsupportedFormula as exc:
        raise ExcelToolError(
            f"The validation rule on this cell uses the function {exc.name}, which this server "
            "cannot evaluate, so the value cannot be checked. Enter the value in the app instead."
        ) from exc
    if isinstance(result, (RangeValue, FormulaError)):
        return False
    if isinstance(result, bool):
        return result
    if isinstance(result, (int, float)):
        return result != 0
    return False


async def enforce(model: SheetModel, row: int, col: int, value: str, allow_invalid: bool) -> str | None:
    """Apply the UI's alert semantics; return a warning note when an invalid value proceeds.

    * invalid + error alert shown + style ``blocking`` -> the UI offers Retry/Cancel only,
      the value is never committed -> error.
    * invalid + error alert shown + style ``warning`` -> the UI asks "Yes/No"; ``allow_invalid``
      is the "Yes" click.
    * invalid + alert not shown + ``blocking`` -> silently reverted in the UI -> error.
    * invalid + alert not shown + ``warning`` -> committed without a dialog.
    """
    valid, message = await validate_value(model, row, col, value)
    if valid:
        return None
    cell = model.get(row, col)
    rule: dict[str, Any] = (cell.dv if cell else None) or {}
    style: str = str(rule.get("errorStyle") or "")
    title: str = str(rule.get("errorTitle") or "") or "Data validation"
    shown: bool = bool(rule.get("showErrorAlert"))
    if style == "blocking":
        raise ExcelToolError(
            f"Data validation ({title}): {message} The value was not entered"
            + (" (blocking error alert: Retry or Cancel only)." if shown else " (blocking rule).")
        )
    if shown and not allow_invalid:
        raise ExcelToolError(
            f"Data validation warning ({title}): {message} The value was not entered. "
            "This rule only warns: call again with allow_invalid=true to enter the value anyway "
            "(the 'Yes' button of the warning dialog)."
        )
    return f"Entered despite data validation warning: {message}"
