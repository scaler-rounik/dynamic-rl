"""Date handling the browser's formula layer applies around the evaluator.

Two pieces of ``frontend/hooks/workbook`` are mirrored here:

* ``dateUtils.parseDateString`` / ``dateToExcelSerial`` - a cell that holds date-like
  *text* (``2026-01-08``, ``1/8/2026``, ``14-Mar-2012``, ``March 14, 2012``...) is seen
  by formulas as that date's serial number (``formulaSpill.getStoredFormulaValue``),
  unless the cell is formatted as Text.
* ``formulaSpill.inferDateFormatFromFormula`` - a numeric formula result in a cell with
  no explicit number format gets a Date format when the formula starts with a
  date-producing function or references a date-formatted cell.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

_MONTHS: dict[str, int] = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4, "apr": 4,
    "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9, "october": 10, "oct": 10, "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}
_EXCEL_EPOCH: date = date(1899, 12, 30)

_PLAIN_NUMBER = re.compile(r"^-?\d+\.?\d*$")
_TIME_ONLY = re.compile(r"^\d{1,2}:\d{2}(:\d{2})?\s*(AM|PM|am|pm)?$")
_ISO = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
_NUM_4 = re.compile(r"^(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})$")
_NUM_2 = re.compile(r"^(\d{1,2})[/\-](\d{1,2})[/\-](\d{2})$")
_MONTH_DAY = re.compile(r"^(\d{1,2})[/\-](\d{1,2})$")
_NAMED_MDY = re.compile(r"^([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})$")
_D_MON_4 = re.compile(r"^(\d{1,2})[/\-]([A-Za-z]+)[/\-](\d{4})$")
_D_MON_2 = re.compile(r"^(\d{1,2})[/\-]([A-Za-z]+)[/\-](\d{2})$")
_MON_D = re.compile(r"^([A-Za-z]+)\s+(\d{1,2})$")


def _make(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _two_digit_year(text: str) -> int:
    value: int = int(text)
    return 1900 + value if value >= 30 else 2000 + value


def parse_date_text(text: str, current_year: int) -> date | None:
    """Port of ``parseDateString``: the date a piece of typed/stored text stands for, or None."""
    trimmed: str = text.strip()
    if not trimmed or _PLAIN_NUMBER.match(trimmed) or _TIME_ONLY.match(trimmed):
        return None
    match = _ISO.match(trimmed)
    if match:
        found = _make(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        if found:
            return found
    for pattern, two_digit in ((_NUM_4, False), (_NUM_2, True)):
        match = pattern.match(trimmed)
        if match:
            a, b = int(match.group(1)), int(match.group(2))
            year: int = _two_digit_year(match.group(3)) if two_digit else int(match.group(3))
            found = _make(year, a, b) or _make(year, b, a)      # US month-first, then day-first
            if found:
                return found
    match = _MONTH_DAY.match(trimmed)
    if match:
        found = _make(current_year, int(match.group(1)), int(match.group(2)))
        if found:
            return found
    match = _NAMED_MDY.match(trimmed)
    if match and match.group(1).lower() in _MONTHS:
        found = _make(int(match.group(3)), _MONTHS[match.group(1).lower()], int(match.group(2)))
        if found:
            return found
    for pattern, two_digit in ((_D_MON_4, False), (_D_MON_2, True)):
        match = pattern.match(trimmed)
        if match and match.group(2).lower() in _MONTHS:
            year = _two_digit_year(match.group(3)) if two_digit else int(match.group(3))
            found = _make(year, _MONTHS[match.group(2).lower()], int(match.group(1)))
            if found:
                return found
    match = _MON_D.match(trimmed)
    if match and match.group(1).lower() in _MONTHS:
        found = _make(current_year, _MONTHS[match.group(1).lower()], int(match.group(2)))
        if found:
            return found
    return None


def date_text_serial(text: str, current_year: int) -> float | None:
    """Excel serial number of date-like text (``dateToExcelSerial``), or None."""
    parsed = parse_date_text(text, current_year)
    if parsed is None:
        return None
    return float((parsed - _EXCEL_EPOCH).days)


# ------------------------------------------------------------- result date formats

DATE_PRODUCING: frozenset[str] = frozenset({"TODAY", "DATE", "DATEVALUE"})
TIME_PRODUCING: frozenset[str] = frozenset({"NOW", "TIME"})
NUMBER_RETURNING: frozenset[str] = frozenset({
    "NETWORKDAYS", "NETWORKDAYS.INTL", "DATEDIF", "DAYS", "DAYS360", "YEARFRAC", "YEAR", "MONTH", "DAY",
    "WEEKDAY", "WEEKNUM", "ISOWEEKNUM", "HOUR", "MINUTE", "SECOND", "TIMEVALUE", "EDATE", "EOMONTH",
    "WORKDAY", "WORKDAY.INTL", "OFFSET", "INDEX", "INDIRECT", "VALUE", "CONCAT", "TEXTJOIN", "TEXT",
    "REPLACE", "SUBSTITUTE", "LEN", "FIND", "SEARCH", "LEFT", "RIGHT", "MID", "ACCRINT", "ACCRINTM",
    "AMORLINC", "COUPDAYBS", "COUPDAYS", "COUPDAYSNC", "COUPNCD", "COUPNUM", "COUPPCD", "CUMIPMT",
    "CUMPRINC", "DISC", "DURATION", "INTRATE", "MDURATION", "ODDFPRICE", "ODDFYIELD", "ODDLPRICE",
    "ODDLYIELD", "PRICE", "PRICEDISC", "PRICEMAT", "RECEIVED", "TBILLEQ", "TBILLPRICE", "TBILLYIELD",
    "XIRR", "XNPV", "YIELD", "YIELDDISC", "YIELDMAT",
})
_DATE_KEYS: tuple[str, ...] = ("date_format_pattern", "date_locale", "time_format_pattern", "time_locale")
_DATE_TIME_FORMATS: frozenset[str] = frozenset({"Date", "Time", "Short Date", "Long Date", "Custom"})
_LEADING_FN = re.compile(r"^=\s*([A-Z][A-Z0-9.]*)\s*\(", re.IGNORECASE)
_CROSS_SHEET_REF = re.compile(          # stripCrossSheetRefs
    r"(?:'(?:[^']|'')*'!|\b\$?[A-Za-z_][A-Za-z0-9_]*!|\b\$?[A-Za-z]+\$?\d+!)"
    r"(?:\$?[A-Za-z]+\$?\d+(?::\$?[A-Za-z]+\$?\d+)?|\$?[A-Za-z]+:\$?[A-Za-z]+|\d+:\d+)"
)
_CELL_REF = re.compile(r"\$?([A-Za-z]+)\$?(\d+)")


def _is_pure_call(formula: str) -> bool:
    """``isPureFunctionCall``: ``=NOW()`` but not ``=NOW()+1/24``."""
    match = _LEADING_FN.match(formula)
    if not match:
        return False
    depth: int = 0
    in_string: bool = False
    for index in range(match.end() - 1, len(formula)):
        ch: str = formula[index]
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return formula[index + 1:].strip() == ""
    return False


def infer_result_format(formula: str, fmt: dict[str, Any], lookup_format: Any) -> dict[str, Any] | None:
    """Format changes the app applies to a numeric formula result, or None for no change.

    ``fmt`` is the cell's current format (backend keys); ``lookup_format(row, col)`` returns
    the format dict of a same-sheet cell or None. The returned dict maps format keys to
    their new value, with ``None`` meaning "remove this key".
    """
    from excel_mcp.a1 import col_index

    current: Any = fmt.get("number_format")
    leading = _LEADING_FN.match(formula)
    name: str | None = leading.group(1).upper() if leading else None
    if name in NUMBER_RETURNING and current in _DATE_TIME_FORMATS and any(fmt.get(key) for key in _DATE_KEYS):
        # a plain-number function sheds a date format it inherited earlier
        return {"number_format": None, **{key: None for key in _DATE_KEYS}}
    if current not in (None, "", "General"):
        return None
    if name in DATE_PRODUCING:
        return {"number_format": "Date", "date_format_pattern": "short-4digit", "date_locale": "en-US"}
    if name in TIME_PRODUCING and _is_pure_call(formula):
        return {"number_format": "Custom", "time_format_pattern": "datetime-ddmmyyyy-24h", "time_locale": "en-US"}
    if name in NUMBER_RETURNING:
        return None
    for match in _CELL_REF.finditer(_CROSS_SHEET_REF.sub("", formula)):
        other = lookup_format(int(match.group(2)) - 1, col_index(match.group(1).upper()))
        if other and other.get("number_format") in ("Date", "Time"):
            inherited: dict[str, Any] = {"number_format": other["number_format"]}
            for key in _DATE_KEYS:
                if other.get(key):
                    inherited[key] = other[key]
            return inherited
    return None


# ------------------------------------------------------------- date display text

_WEEKDAY_NAMES: tuple[str, ...] = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_MONTH_NAMES: tuple[str, ...] = (
    "January", "February", "March", "April", "May", "June", "July", "August", "September",
    "October", "November", "December",
)


def serial_to_date(serial: float) -> date | None:
    """The calendar day of a spreadsheet serial number (the grid's ``excelSerialToDate``)."""
    from datetime import timedelta

    whole: int = int(serial // 1)
    try:
        return date(1899, 12, 31) + timedelta(days=whole - 1 if whole >= 60 else whole)
    except OverflowError:
        return None


def date_display(value: Any, fmt: dict[str, Any]) -> str | None:
    """How the grid shows a date-formatted number, for the formats whose text is fixed.

    ``Short Date`` -> ``8/18/2026``, ``Long Date`` -> ``Tuesday, August 18, 2026`` and the
    ``Date`` format with the en-US patterns the app applies itself. Other patterns, other
    locales and non-numbers give ``None`` (the caller then reports no display text).
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        return None
    kind: Any = fmt.get("number_format")
    if kind not in ("Short Date", "Long Date", "Date"):
        return None
    day = serial_to_date(float(value))
    if day is None:
        return None
    short: str = f"{day.month}/{day.day}/{day.year}"
    long: str = f"{_WEEKDAY_NAMES[day.weekday()]}, {_MONTH_NAMES[day.month - 1]} {day.day}, {day.year}"
    if kind == "Short Date":
        return short
    if kind == "Long Date":
        return long
    if (fmt.get("date_locale") or "en-US") != "en-US":
        return None
    pattern: str = str(fmt.get("date_format_pattern") or "short-locale")
    return {
        "short-locale": short, "short-4digit": short, "long-locale": long,
        "iso": day.isoformat(),
        "month-day-year": f"{_MONTH_NAMES[day.month - 1]} {day.day}, {day.year}",
        "short-2digit": f"{day.month}/{day.day}/{day.year % 100:02d}",
        "dd-mm-yyyy": f"{day.day:02d}-{day.month:02d}-{day.year}",
    }.get(pattern)
