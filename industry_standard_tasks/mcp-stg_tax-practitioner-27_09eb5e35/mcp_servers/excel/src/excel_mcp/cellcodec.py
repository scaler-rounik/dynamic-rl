"""Conversions between backend cell rows and the in-memory cell the tools edit.

These mirror, field for field, what the frontend does when it loads a sheet
(``lib/api/transforms/sheetTransforms.ts``: ``cellResponseToCell`` / ``applyFormatToCell``)
and when it saves changed cells (``hooks/workbook/persistence.ts``: ``saveCellsToBackend``),
so a cell written through a tool has the same ``value`` / ``data_type`` / ``format`` /
``dv`` payload the browser would have sent to ``POST /api/cells/batch``.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

from excel_mcp.formula import FormulaError

# Format keys the frontend restores only when truthy (applyFormatToCell).
_TRUTHY_KEYS: tuple[str, ...] = (
    "font_name", "font_size", "font_bold", "font_italic", "font_underline", "font_strikethrough",
    "font_color", "fill_color", "custom_fill_color", "horizontal_align", "vertical_align",
    "wrap_text", "indent", "date_format_pattern", "date_locale", "time_format_pattern",
    "time_locale", "merge_info", "border_top", "border_right", "border_bottom", "border_left",
)
# ...and the ones restored whenever they are present (not null).
_PRESENT_KEYS: tuple[str, ...] = ("text_rotation", "decimal_places", "is_checkbox")

# Order in which saveCellsToBackend emits the format keys.
FORMAT_KEY_ORDER: tuple[str, ...] = (
    "font_name", "font_size", "font_bold", "font_italic", "font_underline", "font_strikethrough",
    "font_color", "fill_color", "custom_fill_color", "horizontal_align", "vertical_align",
    "wrap_text", "text_rotation", "indent", "number_format", "decimal_places",
    "thousands_separator", "negative_number_format",
    "date_format_pattern", "date_locale", "time_format_pattern", "time_locale",
    "border_top", "border_right", "border_bottom", "border_left", "is_checkbox",
    "merge_info", "data_validation",
)


def js_number_str(value: float | int) -> str:
    """``String(number)`` as JavaScript prints it (what the UI sends as the cell value)."""
    number: float = float(value)
    if math.isnan(number):
        return "NaN"
    if math.isinf(number):
        return "Infinity" if number > 0 else "-Infinity"
    if number == int(number) and abs(number) < 1e21:
        return str(int(number))
    text: str = repr(number)
    if "e" in text or "E" in text:
        mantissa, exponent = text.lower().split("e")
        exp: int = int(exponent)
        if -7 <= exp < 21:
            return format(number, "f").rstrip("0").rstrip(".") if exp < 0 else str(int(number))
        return f"{mantissa.rstrip('0').rstrip('.') if '.' in mantissa else mantissa}e{'+' if exp > 0 else '-'}{abs(exp)}"
    return text


def js_parse_float(text: str) -> float | None:
    """``parseFloat`` for the plain decimal strings the backend stores."""
    match = re.match(r"^\s*[-+]?(?:\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?)", text)
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


@dataclass
class Cell:
    """One sheet cell as the tools see it."""

    row: int
    col: int
    v: Any = None                      # float | bool | str | None
    f: str | None = None               # formula text, with leading "="
    fmt: dict[str, Any] = field(default_factory=dict)   # backend format_data keys
    dv: dict[str, Any] | None = None   # data validation object
    hl: str | None = None              # hyperlink
    id: int | None = None              # backend cells.id when the row exists
    stored_format_hash: str | None = None
    stored_dv: str | None = None
    stored_type: str | None = None
    display: str | None = None

    def is_blank(self) -> bool:
        return (self.v is None or self.v == "") and not self.f

    def has_anything(self) -> bool:
        return not self.is_blank() or bool(self.fmt) or bool(self.dv) or bool(self.hl)

    def calc_value(self) -> Any:
        """Value as formulas see it (seeded formula cells cache numbers as text)."""
        if self.f and isinstance(self.v, str):
            if self.v.startswith("#") and self.v.endswith(("!", "?", "A")):
                return FormulaError(self.v)
            if self.stored_type not in ("string", "boolean"):
                number = _strict_float(self.v)
                if number is not None:
                    return number
                if self.v.upper() in ("TRUE", "FALSE"):
                    return self.v.upper() == "TRUE"
        if self.v == "":
            return None
        return self.v

    def operand_value(self, current_year: int) -> Any:
        """Value as the app's formulas read this cell (``getStoredFormulaValue``).

        Like :meth:`calc_value`, and date-like text (``2026-01-08``, ``1/8/2026``...) is read
        as that date's serial number unless the cell is formatted as Text.
        """
        value: Any = self.calc_value()
        if isinstance(value, str) and value != "" and self.fmt.get("number_format") != "Text":
            from excel_mcp.dates import date_text_serial

            serial = date_text_serial(value, current_year)
            if serial is not None:
                return serial
        return value

    def display_text(self) -> str:
        """What the UI calls ``cell.m || String(cell.v)``."""
        if self.display:
            return self.display
        return value_to_text(self.v)

    def current_display(self, value: Any = None) -> str | None:
        """The stored display text, or None when it no longer matches the cell's value.

        ``cells.display_value`` is written when a workbook is seeded/imported and is not
        refreshed by ``POST /api/cells/batch``, so after an edit it still shows the old
        text. ``value`` overrides the value to compare against (a freshly calculated one).
        """
        if not self.display:
            return None
        actual: Any = self.calc_value() if value is None else value
        if isinstance(actual, bool) or actual is None:
            return self.display
        if isinstance(actual, (int, float)):
            shown = _display_number(self.display)
            if shown is None:
                return self.display if _same_date(self.display, float(actual)) is not False else None
            number, decimals = shown
            return self.display if abs(number - float(actual)) <= 0.5 * 10 ** (-decimals) + 1e-9 else None
        return self.display if self.display == str(actual) else None


def _same_date(text: str, serial: float) -> bool | None:
    """Whether date text (``31/12/2025``, ``Dec 31, 2025``...) shows the date of a serial number;
    ``None`` when the text is not a date (a time, a fraction: it cannot be compared)."""
    from excel_mcp.dates import date_text_serial, serial_to_date

    day = serial_to_date(serial) if serial > 0 else None
    shown = date_text_serial(text, day.year if day is not None else 2000)
    if shown is None:
        return None
    return int(shown) == int(math.floor(serial))


def _display_number(text: str) -> tuple[float, int] | None:
    """The number a formatted display text shows and its decimals (``$1,234.50`` -> 1234.5, 2)."""
    body: str = text.strip()
    negative: bool = body.startswith("(") and body.endswith(")")
    body = body.strip("()")
    percent: bool = body.endswith("%")
    body = re.sub(r"[,$\u20ac\u00a3\s%]", "", body)
    if not re.fullmatch(r"-?\d+(\.\d+)?", body):
        return None
    decimals: int = len(body.split(".")[1]) if "." in body else 0
    number: float = float(body)
    if percent:
        number, decimals = number / 100.0, decimals + 2
    return (-number if negative else number), decimals


def _strict_float(text: str) -> float | None:
    if re.fullmatch(r"\s*-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?\s*", text):
        return float(text)
    return None


def value_to_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return js_number_str(value)
    return str(value)


def normalize_loaded_format(fmt: dict[str, Any] | None) -> dict[str, Any]:
    """Keep exactly the properties ``applyFormatToCell`` would put on the cell."""
    if not fmt:
        return {}
    out: dict[str, Any] = {}
    for key in _TRUTHY_KEYS:
        if fmt.get(key):
            out[key] = fmt[key]
    for key in _PRESENT_KEYS:
        if fmt.get(key) is not None:
            out[key] = fmt[key]
    if fmt.get("number_format"):
        out["number_format"] = fmt["number_format"]
    elif fmt.get("numberFormat"):
        out["number_format"] = fmt["numberFormat"]
    # Format Cells > Number's "Use 1000 Separator" and negative-number style
    # (``applyNumberFormatOptions``): the first whenever present, as a boolean.
    if fmt.get("thousands_separator") is not None:
        out["thousands_separator"] = bool(fmt["thousands_separator"])
    if fmt.get("negative_number_format"):
        out["negative_number_format"] = fmt["negative_number_format"]
    return out


def infer_number_format_options(fmt: dict[str, Any], value: Any, display: str | None) -> None:
    """``inferNumberFormatOptions``: a Number cell saved before the app stored "Use 1000
    Separator" and the negative-number style still shows them in its display text
    (``33,650,000``, ``(99,162)``); the UI reads them from there when it loads the cell, and
    saves them with the cell from then on. Explicit options always win.
    """
    if fmt.get("number_format") != "Number" or isinstance(value, bool) or not isinstance(value, (int, float)):
        return
    if not display:
        return
    shown: str = display.strip()
    if "thousands_separator" not in fmt and re.search(r"\d,\d{3}", shown):
        fmt["thousands_separator"] = True
    if "negative_number_format" not in fmt and value < 0 and re.fullmatch(r"\(.*\)", shown):
        fmt["negative_number_format"] = "parens"


# ``ISO_DATE`` of ``lib/cellDataType.ts`` (and ``app/utils/cell_types.py``): ISO date text,
# optionally with a time, that is also a real calendar day.
_ISO_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})(?:[ T]\d{2}:\d{2}:\d{2})?")


def is_iso_date_text(value: Any) -> bool:
    """``isDateValue``: whether a text value is an ISO date the pinned UI saves as ``date``."""
    if not isinstance(value, str):
        return False
    match = _ISO_DATE.fullmatch(value)
    if not match:
        return False
    import datetime as _dt

    try:
        _dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return False
    return True


# Set once the server knows which build of the app it serves (``identity.newer_ui``): the
# pinned build's UI saves ISO date text with ``data_type`` "date" (``resolveCellDataType``),
# the build in the 2026-10-04 image as "string".
DATE_TEXT_TYPED: bool = False


def cell_from_response(row: dict[str, Any], formats: dict[str, dict[str, Any]] | None) -> Cell:
    """Backend ``CellResponse`` -> :class:`Cell` (mirror of ``cellResponseToCell``)."""
    raw: Any = row.get("value")
    data_type: str = row.get("data_type") or "string"
    value: Any = raw
    if data_type == "number" and raw is not None:
        parsed = js_parse_float(str(raw))
        if parsed is not None:
            value = parsed
    elif data_type == "boolean" and raw is not None:
        value = str(raw).lower() == "true"
    elif row.get("formula") and data_type not in ("string", "number", "boolean") and isinstance(raw, str):
        # Seeded formula cells carry data_type "formula" and cache the result as text. The
        # browser recalculates every formula when it loads a sheet, so the cell it holds (and
        # re-saves) is typed; do the same so a re-saved cell keeps a numeric data_type.
        number = _strict_float(raw)
        if number is not None:
            value = number
        elif raw.upper() in ("TRUE", "FALSE"):
            value = raw.upper() == "TRUE"
    stored_fmt: dict[str, Any] | None = None
    if row.get("format_hash") and formats:
        stored_fmt = formats.get(row["format_hash"])
    fmt: dict[str, Any] = normalize_loaded_format(stored_fmt)
    if data_type == "number":
        infer_number_format_options(fmt, value, row.get("display_value"))
    dv: dict[str, Any] | None = None
    if row.get("dv"):
        try:
            parsed_dv = json.loads(row["dv"])
            dv = parsed_dv if isinstance(parsed_dv, dict) else None
        except (TypeError, ValueError):
            dv = None
    if stored_fmt and isinstance(stored_fmt.get("data_validation"), dict):
        dv = stored_fmt["data_validation"]
    return Cell(
        row=row["row"], col=row["col"], v=value, f=row.get("formula") or None, fmt=fmt, dv=dv,
        hl=row.get("hyperlink") or None, id=row.get("id"),
        stored_format_hash=row.get("format_hash"), stored_dv=row.get("dv") or None,
        stored_type=data_type, display=row.get("display_value") or None,
    )


def ordered_format(cell: Cell) -> dict[str, Any]:
    """The ``format`` object ``saveCellsToBackend`` builds for this cell."""
    source: dict[str, Any] = dict(cell.fmt)
    source.pop("data_validation", None)
    if cell.dv:
        source["data_validation"] = cell.dv
    out: dict[str, Any] = {}
    for key in FORMAT_KEY_ORDER:
        if key in source and source[key] is not None:
            out[key] = source[key]
    for key, val in source.items():
        if key not in out and val is not None:
            out[key] = val
    return out


def cell_to_operation(cell: Cell) -> dict[str, Any]:
    """Batch operation for one cell (mirror of ``saveCellsToBackend`` / ``resolveCellDataType``)."""
    fmt: dict[str, Any] = ordered_format(cell)
    if cell.is_blank() and not fmt and not cell.dv and not cell.hl:
        return {"op": "delete", "row": cell.row, "col": cell.col}
    data_type: str = "string"
    if isinstance(cell.v, bool):
        data_type = "boolean"
    elif isinstance(cell.v, (int, float)):
        data_type = "number"
    elif DATE_TEXT_TYPED and is_iso_date_text(cell.v):
        data_type = "date"
    value: str | None
    if cell.v is None:
        value = None
    elif isinstance(cell.v, bool):
        value = "true" if cell.v else "false"
    elif isinstance(cell.v, (int, float)):
        value = js_number_str(cell.v)
    else:
        value = str(cell.v)
    return {
        "op": "set", "row": cell.row, "col": cell.col,
        "value": value, "formula": cell.f or None, "data_type": data_type,
        "format": fmt or None, "hyperlink": cell.hl or None,
        "dv": json.dumps(cell.dv, separators=(",", ":"), ensure_ascii=False) if cell.dv else None,
    }


@dataclass
class ParsedInput:
    """Result of interpreting typed text the way the grid's ``setCellInput`` does."""

    v: Any = None
    f: str | None = None
    number_format: str | None = None
    decimal_places: int | None = None


def parse_input(raw: str) -> ParsedInput:
    """Interpret text typed into a cell (port of ``setCellInput``).

    ``'text`` forces text; ``=...`` is a formula; ``TRUE``/``FALSE`` become booleans;
    ``34%`` becomes 0.34 with the Percentage format; ``1,234.5`` becomes 1234.5 with the
    Comma format; whole-string numbers become numbers; anything else is trimmed text.
    """
    text: str = raw.strip()
    if text.startswith("'") and len(text) > 1:
        return ParsedInput(v=text[1:])
    if text.startswith("="):
        return ParsedInput(f=text)
    upper: str = text.upper()
    if upper in ("TRUE", "FALSE"):
        return ParsedInput(v=upper == "TRUE")
    percent = re.fullmatch(r"(-?\d*\.?\d+)%", text)
    if percent:
        digits: str = percent.group(1)
        places: int = len(digits.split(".")[1]) if "." in digits else 0
        return ParsedInput(v=float(digits) / 100.0, number_format="Percentage", decimal_places=places)
    if text != "" and re.fullmatch(r"-?\d+\.?\d*([eE][+-]?\d+)?", text):
        return ParsedInput(v=float(text))
    if text != "" and re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", text):
        dot: int = text.find(".")
        return ParsedInput(
            v=float(text.replace(",", "")), number_format="Comma",
            decimal_places=len(text) - dot - 1 if dot >= 0 else 0,
        )
    return ParsedInput(v=text or None)


def input_text(value: Any) -> str:
    """Turn a JSON tool argument (str/number/bool/None) into the text a user would type."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return js_number_str(value)
    return str(value)
