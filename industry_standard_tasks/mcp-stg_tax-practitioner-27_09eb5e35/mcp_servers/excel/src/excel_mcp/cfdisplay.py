"""What the grid draws on a cell because of conditional formatting.

The app stores a rule (its range, condition and format) and the browser works out, sheet by
sheet, which cells each enabled rule paints (``lib/conditionalFormatting/evaluator.ts``:
``evaluateRules``). Nothing of that is saved in the cells. ``painted`` is a port of that
evaluation, so that a formatting read can report the colour a person sees on the grid.
The rules themselves stay in Manage Rules (``list_conditional_formatting_rules``).
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterator
from typing import Any

from excel_mcp.a1 import col_index
from excel_mcp.cellcodec import js_number_str
from excel_mcp.formula import (
    EvalContext,
    FormulaError,
    FormulaSyntaxError,
    RangeValue,
    UnsupportedFormula,
    evaluate,
    parse_formula,
)

Key = tuple[int, int]
# One cell as the evaluation sees it: (value, display text). A missing cell is absent.
Seen = tuple[Any, str]
Style = dict[str, Any]

MAX_ROW_INDEX: int = 999      # rangeUtils.ts: a whole-column reference covers rows 1-1000
MAX_COL_INDEX: int = 25       # ... and a whole-row reference columns A-Z

_COLOR_SCALES: dict[str, tuple[str, str, str, bool]] = {   # id -> top, mid, bottom, three colours
    "GYR": ("#63be7b", "#ffeb84", "#f8696b", True), "RYG": ("#f8696b", "#ffeb84", "#63be7b", True),
    "GWR": ("#63be7b", "#ffffff", "#f8696b", True), "RWG": ("#f8696b", "#ffffff", "#63be7b", True),
    "BWR": ("#5a8ac6", "#ffffff", "#f8696b", True), "RWB": ("#f8696b", "#ffffff", "#5a8ac6", True),
    "WR": ("#ffffff", "#fcb4b5", "#f8696b", False), "RW": ("#f8696b", "#fcb4b5", "#ffffff", False),
    "GW": ("#63be7b", "#b1debb", "#ffffff", False), "WG": ("#ffffff", "#b1debb", "#63be7b", False),
    "GY": ("#63be7b", "#a9d47f", "#ffeb84", False), "YG": ("#ffeb84", "#a9d47f", "#63be7b", False),
}
_DATA_BAR_COLORS: dict[str, str] = {
    "blue": "#1e8bcd", "green": "#107c10", "red": "#d13438", "orange": "#ff8c00",
    "light-blue": "#83beec", "purple": "#881798",
}
_NEGATIVE_BAR_COLOR: str = "#d13438"
_ICON_THRESHOLDS: dict[int, tuple[int, ...]] = {3: (67, 33), 4: (75, 50, 25), 5: (80, 60, 40, 20)}
_ICON_SETS: frozenset[str] = frozenset({     # iconSetConfigs.ts; the leading digit is the icon count
    "3-arrows-colored", "3-arrows-gray", "3-triangles", "4-arrows-colored", "4-arrows-gray",
    "5-arrows-colored", "5-arrows-gray-1", "5-arrows-gray-2", "3-traffic-unrimmed", "3-traffic-rimmed",
    "3-signs", "4-traffic", "4-red-to-black", "3-symbols-circled", "3-symbols-uncircled", "3-flags",
    "3-stars", "4-ratings", "5-ratings", "5-quarters", "5-boxes",
})
# Rule style key -> the name read tools use for it.
STYLE_NAMES: tuple[tuple[str, str], ...] = (
    ("bg", "fill_color"), ("fc", "font_color"), ("bl", "bold"), ("it", "italic"),
    ("ul", "underline"), ("cl", "strikethrough"),
)
_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)")


def js_number(value: Any) -> float | None:
    """``Number(x)`` for a string: blank is 0, anything that is not a number is None."""
    text: str = str(value).strip()
    if text == "":
        return 0.0
    if _NUMBER.fullmatch(text):
        return float(text)
    if re.fullmatch(r"[+-]?Infinity", text):
        return -math.inf if text.startswith("-") else math.inf
    if re.fullmatch(r"0[xX][0-9a-fA-F]+", text):
        return float(int(text, 16))
    return None


def _js_string(value: Any) -> str:
    """``String(v)`` as the browser prints a cell value."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return js_number_str(value)
    return str(value)


def _numeric(seen: Seen | None) -> float | None:
    """``getNumericValue``: numbers, and text that reads as a number."""
    if seen is None:
        return None
    value: Any = seen[0]
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        return js_number(value)
    return None


def _display(seen: Seen | None) -> str:
    """``getDisplayValue``: the formatted text when there is one, else the value as text."""
    if seen is None:
        return ""
    return seen[1] or _js_string(seen[0])


def _token(token: str) -> tuple[int, int]:
    text: str = token.strip().replace("$", "")
    if re.fullmatch(r"[A-Za-z]+", text):
        return (-1, col_index(text.upper()))
    if re.fullmatch(r"\d+", text):
        return (int(text) - 1, -1)
    match = re.fullmatch(r"([A-Za-z]+)(\d+)", text)
    if not match:
        raise ValueError(token)
    return (int(match.group(2)) - 1, col_index(match.group(1).upper()))


def parse_rule_ranges(ranges: Any) -> list[tuple[int, int, int, int]]:
    """A rule's ``ranges`` ('A1:A10,C1:C10', 'B:B', '2:5') as (r1, c1, r2, c2) blocks."""
    out: list[tuple[int, int, int, int]] = []
    for segment in str(ranges or "").split(","):
        if not segment.strip():
            continue
        parts = segment.split(":")
        try:
            start = _token(parts[0])
            if len(parts) == 1:
                out.append((0 if start[0] < 0 else start[0], 0 if start[1] < 0 else start[1],
                            MAX_ROW_INDEX if start[0] < 0 else start[0], MAX_COL_INDEX if start[1] < 0 else start[1]))
                continue
            end = _token(parts[1])
        except (ValueError, IndexError):
            continue
        r1, r2 = (0 if start[0] < 0 else start[0]), (MAX_ROW_INDEX if end[0] < 0 else end[0])
        c1, c2 = (0 if start[1] < 0 else start[1]), (MAX_COL_INDEX if end[1] < 0 else end[1])
        out.append((min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2)))
    return out


class _Unsupported(Exception):
    """A rule this port does not evaluate (the grid still draws it)."""


class _Sheet:
    def __init__(self, cells: dict[Key, Seen]) -> None:
        self.cells: dict[Key, Seen] = cells
        self.stopped: set[Key] = set()

    def walk(self, block: tuple[int, int, int, int]) -> Iterator[tuple[Key, Seen | None]]:
        r1, c1, r2, c2 = block
        for row in range(r1, r2 + 1):
            for col in range(c1, c2 + 1):
                if (row, col) not in self.stopped:
                    yield (row, col), self.cells.get((row, col))

    def numbers(self, block: tuple[int, int, int, int]) -> list[tuple[Key, float]]:
        return [(key, num) for key, seen in self.walk(block) if (num := _numeric(seen)) is not None]


def _threshold(value: str) -> float | None:
    """``resolveNumericValue``: a number, or a formula such as '=TODAY()' without cell references."""
    if value.startswith("="):
        try:
            result: Any = evaluate(parse_formula(value), EvalContext(get_cell=lambda _s, _r, _c: None))
        except (FormulaSyntaxError, UnsupportedFormula, RecursionError):
            return None
        if isinstance(result, RangeValue):
            return None
        if isinstance(result, bool) or isinstance(result, FormulaError):
            return None
        if isinstance(result, (int, float)):
            return float(result)
        return js_number(result) if isinstance(result, str) else None
    return js_number(value)


def _cell_is(sheet: _Sheet, block: tuple[int, int, int, int], operator: str | None, values: list[str]) -> list[Key]:
    first: str = values[0] if values else ""
    if operator in ("greaterThan", "lessThan", "greaterThanOrEqual", "lessThanOrEqual"):
        limit = _threshold(first) if values else None
        if limit is None:
            return []
        test: Callable[[float], bool] = {
            "greaterThan": lambda n: n > limit, "lessThan": lambda n: n < limit,
            "greaterThanOrEqual": lambda n: n >= limit, "lessThanOrEqual": lambda n: n <= limit,
        }[operator]
        return [key for key, num in sheet.numbers(block) if test(num)]
    if operator in ("between", "notBetween"):
        if len(values) < 2:
            return []
        low, high = _threshold(values[0]), _threshold(values[1])
        if low is None or high is None:
            return []
        low, high = min(low, high), max(low, high)
        inside = operator == "between"
        return [key for key, num in sheet.numbers(block) if (low <= num <= high) is inside]
    if operator in ("equalTo", "notEqualTo"):
        if not values or (operator == "notEqualTo" and not first):
            return []
        target = _threshold(first)
        want_equal = operator == "equalTo"
        out: list[Key] = []
        for key, seen in sheet.walk(block):
            if seen is None or seen[0] is None:
                continue
            if target is not None:
                num = _numeric(seen)
                if num is not None and (num == target) is want_equal:
                    out.append(key)
            elif (_display(seen).lower() == first.lower()) is want_equal:
                out.append(key)
        return out
    if operator in ("textContains", "textNotContains", "textBeginsWith", "textEndsWith"):
        if not first:
            return []
        needle: str = first.lower()
        out = []
        for key, seen in sheet.walk(block):
            shown: str = _display(seen).lower()
            if not shown:
                continue
            hit: bool = {
                "textContains": needle in shown, "textNotContains": needle not in shown,
                "textBeginsWith": shown.startswith(needle), "textEndsWith": shown.endswith(needle),
            }[operator]
            if hit:
                out.append(key)
        return out
    if operator in ("duplicateValues", "uniqueValues"):
        mode: str = "unique" if operator == "uniqueValues" else (first or "duplicate")
        raw = {key: _js_string(seen[0]).lower() for key, seen in sheet.walk(block) if seen is not None and _js_string(seen[0])}
        counts: dict[str, int] = {}
        for text in raw.values():
            counts[text] = counts.get(text, 0) + 1
        return [key for key, text in raw.items()
                if (mode == "duplicate" and counts[text] > 1) or (mode == "unique" and counts[text] == 1)]
    if operator in ("blanks", "noBlanks", "errors", "noErrors"):
        out = []
        for key, seen in sheet.walk(block):
            blank: bool = seen is None or seen[0] is None or seen[0] == ""
            error: bool = seen is not None and isinstance(seen[0], str) and seen[0].startswith("#")
            if {"blanks": blank, "noBlanks": not blank, "errors": error, "noErrors": not error}[operator]:
                out.append(key)
        return out
    if operator == "dateOccurring":
        raise _Unsupported(operator)
    return []


def _top10(sheet: _Sheet, block: tuple[int, int, int, int], operator: str | None, values: list[str]) -> list[Key]:
    if len(values) < 2 or not re.fullmatch(r"\s*[+-]?\d+.*", values[0]):
        return []
    count: int = int(re.match(r"\s*[+-]?\d+", values[0]).group(0))   # type: ignore[union-attr]  # parseInt
    if count <= 0:
        return []
    top: bool = operator == "top"
    numbers = sorted(sheet.numbers(block), key=lambda item: -item[1] if top else item[1])
    if not numbers:
        return []
    take: int = max(1, len(numbers) * count // 100) if values[1] == "percent" else min(count, len(numbers))
    limit: float = numbers[min(take - 1, len(numbers) - 1)][1]
    return [key for key, num in numbers if (num >= limit if top else num <= limit)]


def _above_average(sheet: _Sheet, block: tuple[int, int, int, int], operator: str | None) -> list[Key]:
    numbers = sheet.numbers(block)
    if not numbers:
        return []
    mean: float = sum(num for _key, num in numbers) / len(numbers)
    test: Callable[[float], bool] = {
        "below": lambda n: n < mean, "equalOrAbove": lambda n: n >= mean, "equalOrBelow": lambda n: n <= mean,
    }.get(operator or "", lambda n: n > mean)
    return [key for key, num in numbers if test(num)]


def _formula(sheet: _Sheet, block: tuple[int, int, int, int], values: list[str]) -> list[Key]:
    if not values or not values[0] or not values[0].startswith("="):
        return []
    try:
        ast = parse_formula(values[0])
    except FormulaSyntaxError:
        return []

    def get_cell(_sheet: str | None, row: int, col: int) -> Any:
        seen = sheet.cells.get((row, col))
        if seen is None or seen[0] is None:
            return None
        value: Any = seen[0]
        if isinstance(value, str) and value.strip() != "":
            number = js_number(value)
            return value if number is None else number
        return value

    out: list[Key] = []
    for key, _seen in sheet.walk(block):
        ctx = EvalContext(get_cell=get_cell, row_offset=key[0] - block[0], col_offset=key[1] - block[1], current=key)
        try:
            result: Any = evaluate(ast, ctx)
        except UnsupportedFormula as exc:
            raise _Unsupported(exc.name) from exc
        except (FormulaSyntaxError, RecursionError, ArithmeticError, ValueError, TypeError):
            continue
        if isinstance(result, RangeValue):
            result = result.rows[0][0] if result.rows and result.rows[0] else None
        if isinstance(result, bool):
            hit = result
        elif isinstance(result, (int, float)):
            hit = result != 0
        else:
            hit = isinstance(result, str) and len(result) > 0
        if hit:
            out.append(key)
    return out


def _mix(first: str, second: str, t: float) -> str:
    # Math.round: halves go up
    parts = [math.floor(int(first[i:i + 2], 16) + (int(second[i:i + 2], 16) - int(first[i:i + 2], 16)) * t + 0.5)
             for i in (1, 3, 5)]
    return "#" + "".join(f"{max(0, min(255, part)):02x}" for part in parts)


def _scales(sheet: _Sheet, rule_type: str, block: tuple[int, int, int, int], values: list[str],
            result: dict[Key, Style]) -> None:
    """Colour scales, data bars and icon sets: every numeric cell of the block gets its own."""
    if not values:
        return
    numbers = sheet.numbers(block)
    if not numbers:
        return
    low: float = min(num for _key, num in numbers)
    high: float = max(num for _key, num in numbers)
    for key, num in numbers:
        style: Style = result.setdefault(key, {})
        if rule_type == "colorScale":
            config = _COLOR_SCALES.get(values[0])
            if config is None:
                return
            t: float = 0.5 if low == high else (num - low) / (high - low)
            top, mid, bottom, three = config
            if not three:
                style["bg"] = _mix(top, bottom, t)
            else:
                style["bg"] = _mix(top, mid, t * 2) if t <= 0.5 else _mix(mid, bottom, (t - 0.5) * 2)
        elif rule_type == "dataBar":
            if len(values) < 2:
                return
            negative: bool = False
            if low < 0 < high:
                axis: float = abs(low) / (abs(low) + high)
                negative = num < 0
                width: float = (abs(num) / abs(low)) * axis if negative else (num / high) * (1 - axis)
            elif low < 0:
                negative = True
                width = 1.0 if low == high else abs(num) / abs(low)
            else:
                width = 1.0 if low == high else (0.0 if high == 0 else num / high)
            style["dataBar"] = {
                "color": _NEGATIVE_BAR_COLOR if negative else _DATA_BAR_COLORS.get(values[1], "#1e8bcd"),
                "length": round(max(0.0, min(1.0, width)), 3),
                "fill": "gradient" if values[0] == "gradient" else "solid",
            }
        elif rule_type == "iconSet":
            if values[0] not in _ICON_SETS:
                return
            limits = _ICON_THRESHOLDS[int(values[0][0])]
            percent: float = 100.0 if low == high else (num - low) / (high - low) * 100
            index: int = next((i for i, limit in enumerate(limits) if percent >= limit), len(limits))
            if len(values) > 2 and values[2] == "reversed":
                index = len(limits) - index
            style["iconSet"] = {"set": values[0], "icon": index + 1, "of": len(limits) + 1}
            if len(values) > 1 and values[1] == "showIconOnly":
                style["skipText"] = True


def painted(rules: list[dict[str, Any]], cells: dict[Key, Seen]) -> tuple[dict[Key, Style], bool]:
    """Cell -> what the enabled rules draw on it, and whether every rule could be worked out.

    ``rules`` are the backend's rows; ``cells`` maps a position to ``(value, display text)``
    with formula cells already holding their current result. The second value is False when
    a rule of a kind this port does not evaluate (a date-occurring rule, a formula with a
    function the server does not implement) is enabled, so its colours are missing.
    """
    sheet = _Sheet(cells)
    result: dict[Key, Style] = {}
    complete: bool = True
    ordered = sorted((r for r in rules if r.get("enabled")), key=lambda r: (r.get("priority") or 0))
    for rule in ordered:
        blocks = parse_rule_ranges(rule.get("ranges"))
        values: list[str] = [str(v) for v in rule.get("values") or []]
        rule_type: str = str(rule.get("rule_type") or "")
        operator: str | None = rule.get("operator")
        style: Style = dict(rule.get("format_style") or {})
        matching: list[Key] = []
        try:
            for block in blocks:
                if rule_type == "cellIs":
                    matching.extend(_cell_is(sheet, block, operator, values))
                elif rule_type == "top10":
                    matching.extend(_top10(sheet, block, operator, values))
                elif rule_type == "aboveAverage":
                    matching.extend(_above_average(sheet, block, operator))
                elif rule_type == "formula":
                    matching.extend(_formula(sheet, block, values))
                elif rule_type in ("colorScale", "dataBar", "iconSet"):
                    _scales(sheet, rule_type, block, values, result)
        except _Unsupported:
            complete = False
            continue
        for key in matching:
            if key in sheet.stopped:
                continue
            existing = result.get(key)
            if not existing:
                result[key] = dict(style)
            else:
                for name in ("bg", "fc"):
                    if style.get(name) and not existing.get(name):
                        existing[name] = style[name]
                for name in ("bl", "it", "ul", "cl"):
                    if style.get(name) is not None and existing.get(name) is None:
                        existing[name] = style[name]
            if rule.get("stop_if_true"):
                sheet.stopped.add(key)
    return {key: style for key, style in result.items() if style}, complete


# Read-tool name of a painted property -> the cell format key that holds the cell's own.
_OWN_FORMAT_KEYS: dict[str, str] = {
    "fill_color": "fill_color", "font_color": "font_color", "bold": "font_bold", "italic": "font_italic",
    "underline": "font_underline", "strikethrough": "font_strikethrough",
}


def _same_as_own(value: Any, own: Any) -> bool:
    if isinstance(value, bool):
        return bool(own) is value
    return str(own or "").lower() == str(value).lower()


def shown_view(style: Style, own_format: dict[str, Any] | None = None) -> dict[str, Any]:
    """A painted style in the words the read tools use for formats.

    Only what the grid draws differently from the cell's own format (``own_format``, backend
    keys) is kept: a rule that paints the colour the cell already has changes nothing on the
    grid, so there is nothing to report.
    """
    own: dict[str, Any] = own_format or {}
    out: dict[str, Any] = {
        name: style[key] for key, name in STYLE_NAMES
        if style.get(key) is not None and not _same_as_own(style[key], own.get(_OWN_FORMAT_KEYS[name]))
    }
    if style.get("dataBar"):
        out["data_bar"] = style["dataBar"]
    if style.get("iconSet"):
        out["icon"] = style["iconSet"]
    if style.get("skipText"):
        out["value_not_drawn"] = True
    return out
