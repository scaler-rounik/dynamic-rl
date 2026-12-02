"""Cell formatting: font, fill, alignment, wrap and number format."""

from __future__ import annotations

import re
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from excel_mcp.a1 import parse_range
from excel_mcp.errors import ExcelToolError
from excel_mcp.model import SheetModel
from excel_mcp.tools._common import destructive

NUMBER_FORMATS: tuple[str, ...] = (
    "General", "Number", "Currency", "Accounting", "Short Date", "Long Date", "Time",
    "Comma", "Percentage", "Fraction", "Scientific", "Text",
)
_TWO_DP_FORMATS: frozenset[str] = frozenset({"Comma", "Currency", "Accounting", "Percentage"})
_HEX_RE = re.compile(r"^#?([0-9A-Fa-f]{6}|[0-9A-Fa-f]{3})$")
MAX_FORMAT_CELLS: int = 5000

NegativeNumbers = Literal["minus", "minusRed", "parens", "parensRed"]

NumberFormat = Literal[
    "General", "Number", "Currency", "Accounting", "Short Date", "Long Date", "Time",
    "Comma", "Percentage", "Fraction", "Scientific", "Text",
]


def _color(value: str, arg: str) -> str:
    text: str = value.strip()
    if not _HEX_RE.match(text):
        raise ExcelToolError(f"{arg}: '{value}' is not a hex colour; use '#RRGGBB' such as '#FF0000'.")
    return text if text.startswith("#") else f"#{text}"


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=destructive("Format Cells"))
    async def format_cells(
        sheet_id: str,
        range: str,
        bold: bool | None = None,
        italic: bool | None = None,
        underline: Literal["single", "double", "none"] | None = None,
        strikethrough: bool | None = None,
        font_name: str | None = None,
        font_size: float | None = None,
        font_color: str | None = None,
        fill_color: str | None = None,
        horizontal_align: Literal["left", "center", "right", "general"] | None = None,
        vertical_align: Literal["top", "middle", "bottom"] | None = None,
        wrap_text: bool | None = None,
        number_format: NumberFormat | None = None,
        decimal_places: int | None = None,
        thousands_separator: bool | None = None,
        negative_numbers: NegativeNumbers | None = None,
    ) -> dict[str, Any]:
        """Apply formatting to every cell of a range (the Home tab's Font / Alignment / Number groups).

        Only the arguments you pass are changed; all other formatting and the cell
        contents are kept. Arguments:
        - `bold`, `italic`: true to turn on, false to turn off.
        - `underline`: 'single', 'double' or 'none'.
        - `strikethrough`: true to strike the cell's text through, false to remove it.
        - `font_name`: font family, e.g. 'Arial', 'Calibri', 'Times New Roman', 'Aptos Narrow'.
        - `font_size`: points; the UI limits it to 8-72 (values outside are clamped).
        - `font_color`, `fill_color`: hex '#RRGGBB'. `fill_color='none'` removes the fill ("No Fill").
        - `horizontal_align`: 'left', 'center', 'right' ('general' removes the setting).
        - `vertical_align`: 'top', 'middle', 'bottom'.
        - `wrap_text`: true to wrap long text inside the cell, false to stop wrapping.
        - `number_format`: one of General, Number, Currency, Accounting, Short Date, Long Date,
          Time, Comma, Percentage, Fraction, Scientific, Text. `decimal_places` (0-30) sets the
          decimals; Comma, Currency, Accounting and Percentage default to 2.
        - `thousands_separator`: Format Cells > Number's "Use 1000 Separator" (1,234 instead of
          1234). `negative_numbers`: how negatives show - 'minus' (-1234), 'minusRed' (red),
          'parens' ((1234)), 'parensRed'. As in the dialog, a cell without a number format gets
          Number with 2 decimals when either is set.
        One call formats the whole range. At most 5000 cells per call. Protected sheets cannot
        be edited.
        """
        rect = parse_range(range)
        given = [bold, italic, underline, strikethrough, font_name, font_size, font_color, fill_color,
                 horizontal_align, vertical_align, wrap_text, number_format, decimal_places,
                 thousands_separator, negative_numbers]
        if all(v is None for v in given):
            raise ExcelToolError("Pass at least one formatting argument (e.g. bold=true).")
        if rect.rows * rect.cols > MAX_FORMAT_CELLS:
            raise ExcelToolError(
                f"range: {rect.a1()} has {rect.rows * rect.cols} cells; format at most {MAX_FORMAT_CELLS} per call."
            )
        if decimal_places is not None and not 0 <= decimal_places <= 30:
            raise ExcelToolError("decimal_places: must be between 0 and 30.")
        if font_name is not None and not font_name.strip():
            raise ExcelToolError("font_name: must not be empty.")
        size: float | None = None
        if font_size is not None:
            if font_size <= 0:
                raise ExcelToolError("font_size: must be a positive number of points (the UI allows 8-72).")
            size = max(8.0, min(72.0, float(font_size)))
            size = int(size) if size == int(size) else size
        text_color: str | None = _color(font_color, "font_color") if font_color is not None else None
        fill: str | None = None
        clear_fill: bool = False
        if fill_color is not None:
            if fill_color.strip().lower() in ("none", "no fill", ""):
                clear_fill = True
            else:
                fill = _color(fill_color, "fill_color")

        model = await SheetModel.load(sheet_id)
        model.ensure_editable()
        for row, col in rect.positions():
            fmt: dict[str, Any] = model.touch(row, col).fmt
            if bold is not None:
                fmt["font_bold"] = bold
            if italic is not None:
                fmt["font_italic"] = italic
            if underline is not None:
                if underline == "none":
                    fmt.pop("font_underline", None)
                else:
                    fmt["font_underline"] = underline
            if strikethrough is not None:
                fmt["font_strikethrough"] = strikethrough
            if font_name is not None:
                fmt["font_name"] = font_name.strip()
            if size is not None:
                fmt["font_size"] = size
            if text_color is not None:
                fmt["font_color"] = text_color
            if fill is not None:
                fmt["fill_color"] = fill
                fmt["custom_fill_color"] = fill
            if clear_fill:
                fmt.pop("fill_color", None)
                fmt.pop("custom_fill_color", None)
            if horizontal_align is not None:
                if horizontal_align == "general":
                    fmt.pop("horizontal_align", None)
                else:
                    fmt["horizontal_align"] = horizontal_align
            if vertical_align is not None:
                fmt["vertical_align"] = vertical_align
            if wrap_text is not None:
                if wrap_text:
                    fmt["wrap_text"] = True
                else:
                    fmt.pop("wrap_text", None)
            if number_format is not None:
                fmt["number_format"] = number_format
                places: Any = decimal_places
                if places is None:
                    places = 2 if number_format in _TWO_DP_FORMATS else fmt.get("decimal_places")
                if places is None:
                    fmt.pop("decimal_places", None)
                else:
                    fmt["decimal_places"] = places
                for key in ("date_format_pattern", "date_locale", "time_format_pattern", "time_locale"):
                    fmt.pop(key, None)
            elif decimal_places is not None:
                fmt["decimal_places"] = decimal_places
            if thousands_separator is not None or negative_numbers is not None:
                # handleSetThousandsSeparator / handleSetNegativeNumberFormat
                fmt["number_format"] = fmt.get("number_format") or "Number"
                if fmt.get("decimal_places") is None:
                    fmt["decimal_places"] = 2
                if thousands_separator is not None:
                    fmt["thousands_separator"] = thousands_separator
                if negative_numbers is not None:
                    fmt["thousands_separator"] = bool(fmt.get("thousands_separator", False))
                    fmt["negative_number_format"] = negative_numbers
        cells: int = len(model.dirty)
        await model.flush_cells(recalc=False)
        applied: dict[str, Any] = {
            "bold": bold, "italic": italic, "underline": underline, "strikethrough": strikethrough,
            "font_name": font_name,
            "font_size": size, "font_color": text_color,
            "fill_color": "none" if clear_fill else fill,
            "horizontal_align": horizontal_align, "vertical_align": vertical_align,
            "wrap_text": wrap_text, "number_format": number_format, "decimal_places": decimal_places,
            "thousands_separator": thousands_separator, "negative_numbers": negative_numbers,
        }
        return {
            "sheet_id": sheet_id, "range": rect.a1(), "cells_formatted": cells,
            "applied": {k: v for k, v in applied.items() if v is not None},
        }
