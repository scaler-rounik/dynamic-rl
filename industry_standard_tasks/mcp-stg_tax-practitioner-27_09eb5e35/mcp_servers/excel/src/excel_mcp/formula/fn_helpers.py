"""Shared coercion helpers for the formula function library."""

from __future__ import annotations

import fnmatch
import math
import re
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from excel_mcp.formula.engine import FormulaError, RangeValue, compare, scalar, to_number, to_text

VALUE = FormulaError("#VALUE!")
NA = FormulaError("#N/A")
NUM = FormulaError("#NUM!")
DIV0 = FormulaError("#DIV/0!")
REF = FormulaError("#REF!")

_EXCEL_EPOCH = date(1899, 12, 30)


def _first_error(values: list[Any]) -> FormulaError | None:
    for value in values:
        if isinstance(value, FormulaError):
            return value
    return None


def _flatten(args: list[Any]) -> list[Any]:
    out: list[Any] = []
    for arg in args:
        if isinstance(arg, RangeValue):
            out.extend(arg.flat())
        else:
            out.append(arg)
    return out


def _numbers(args: list[Any]) -> list[float] | FormulaError:
    """Numeric values the way SUM/AVERAGE see them: range text/blank/bool are skipped."""
    out: list[float] = []
    for arg in args:
        if isinstance(arg, RangeValue):
            for value in arg.flat():
                if isinstance(value, FormulaError):
                    return value
                if isinstance(value, bool) or value is None or isinstance(value, str):
                    continue
                out.append(float(value))
        else:
            if arg is None:
                continue
            number = to_number(arg)
            if isinstance(number, FormulaError):
                return number
            out.append(number)
    return out


def _num(value: Any) -> float | FormulaError:
    return to_number(scalar(value))


def _int_arg(value: Any, default: int | None = None) -> int | FormulaError:
    if value is None and default is not None:
        return default
    number = _num(value)
    return number if isinstance(number, FormulaError) else int(math.floor(number + 1e-9)) if number >= 0 else int(math.ceil(number - 1e-9))


def _truthy(value: Any) -> bool | FormulaError:
    value = scalar(value)
    if isinstance(value, FormulaError):
        return value
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        upper = value.strip().upper()
        if upper == "TRUE":
            return True
        if upper == "FALSE":
            return False
    return VALUE


def _round_half_away(number: float, digits: int) -> float:
    factor = 10.0 ** digits
    scaled = number * factor
    rounded = math.floor(abs(scaled) + 0.5 + 1e-9) * (1 if scaled >= 0 else -1)
    return rounded / factor


def _criteria(criterion: Any) -> Callable[[Any], bool]:
    """Build a matcher for SUMIF/COUNTIF style criteria (``">5"``, ``"<>x"``, ``"a*"``)."""
    criterion = scalar(criterion)
    op, operand = "=", criterion
    if isinstance(criterion, str):
        match = re.match(r"^(<>|<=|>=|=|<|>)(.*)$", criterion)
        if match:
            op, operand = match.group(1), match.group(2)
        text = str(operand)
        try:
            operand = float(text.replace(",", "")) if text.strip() != "" else text
        except ValueError:
            upper = text.strip().upper()
            operand = True if upper == "TRUE" else False if upper == "FALSE" else text

    def test(value: Any) -> bool:
        if isinstance(value, FormulaError):
            return False
        if isinstance(operand, str):
            cell_text = to_text(value)
            if op in ("=", "<>"):
                if "*" in operand or "?" in operand:
                    hit = fnmatch.fnmatchcase(cell_text.lower(), operand.lower())
                else:
                    hit = cell_text.lower() == operand.lower()
                return hit if op == "=" else not hit
            if value is None or not isinstance(value, str):
                return False
            order = compare(value, operand)
        else:
            if isinstance(operand, bool):
                if not isinstance(value, bool):
                    return op == "<>"
                order = compare(value, operand)
            else:
                if isinstance(value, bool) or value is None:
                    return op == "<>"
                if isinstance(value, str):
                    try:
                        value = float(value.replace(",", ""))
                    except ValueError:
                        return op == "<>"
                order = compare(float(value), float(operand))
        return {"=": order == 0, "<>": order != 0, "<": order < 0, ">": order > 0,
                "<=": order <= 0, ">=": order >= 0}[op]

    return test


def _as_range(value: Any) -> RangeValue:
    return value if isinstance(value, RangeValue) else RangeValue([[value]])


def _serial(value: date | datetime) -> float:
    if isinstance(value, datetime):
        delta = value - datetime(1899, 12, 30)
        return delta.days + delta.seconds / 86400.0
    return float((value - _EXCEL_EPOCH).days)


def _from_serial(value: Any) -> datetime | FormulaError:
    value = scalar(value)
    if isinstance(value, str):
        parsed = _parse_date(value)
        if parsed is None:
            return VALUE
        return datetime(parsed.year, parsed.month, parsed.day)
    number = to_number(value)
    if isinstance(number, FormulaError):
        return number
    if number < 0:
        return NUM
    return datetime(1899, 12, 30) + timedelta(days=number)


def _parse_date(text: str) -> date | None:
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%d-%b-%Y", "%d-%b-%y", "%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _text(value: Any) -> str | FormulaError:
    value = scalar(value)
    return value if isinstance(value, FormulaError) else to_text(value)
