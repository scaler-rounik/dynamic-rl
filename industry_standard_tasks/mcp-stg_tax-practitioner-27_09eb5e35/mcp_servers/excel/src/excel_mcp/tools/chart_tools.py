"""Charts embedded in a sheet (Insert > Charts and the Chart tab / sidebar)."""

from __future__ import annotations

import copy
import random
import time
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from excel_mcp.a1 import Rect, col_letter, parse_range
from excel_mcp.errors import ExcelToolError
from excel_mcp.model import SheetModel
from excel_mcp.tools._common import additive, destructive

ChartKind = Literal[
    "column", "bar", "pie", "doughnut", "scatter", "line", "area", "radar", "funnel",
    "treemap", "sunburst", "waterfall", "histogram", "pareto", "box-whisker", "combo",
]
_TYPE_ALIASES: dict[str, str] = {"pie": "pie-2d", "doughnut": "pie-doughnut"}
SUBTYPES: dict[str, tuple[str, ...]] = {
    "column": ("clustered", "stacked", "percentStacked"),
    "bar": ("clustered", "stacked", "percentStacked"),
    "line": ("line", "stacked", "percentStacked", "lineWithMarkers", "stackedWithMarkers",
             "percentStackedWithMarkers"),
    "scatter": ("scatter-markers-only", "scatter-smooth-markers", "scatter-smooth",
                "scatter-line-markers", "scatter-line"),
    "area": ("area", "stacked", "percentStacked"),
    "radar": ("radar", "radarMarkers", "radarFilled"),
    "combo": ("combo-column-line", "combo-column-line-secondary", "combo-stacked-area-column"),
}
_AXIS_TYPES: frozenset[str] = frozenset(
    {"bar", "column", "line", "scatter", "area", "waterfall", "histogram", "pareto", "box-whisker"}
)
_BASE36: str = "0123456789abcdefghijklmnopqrstuvwxyz"

# DEFAULT_BAR_CHART_AXIS_SETTINGS from types/spreadsheet.ts
_DEFAULT_AXIS: dict[str, Any] = {
    "categoryAxis": {
        "display": True, "gapWidth": 182, "majorTickMark": "none", "minorTickMark": "none",
        "reverseOrder": False, "crossesAt": "automatic", "labelPosition": "nextTo",
        "font": {"fontFamily": "Aptos Narrow", "fontSize": 9},
        "majorGridlines": {"enabled": False}, "minorGridlines": {"enabled": False},
    },
    "valueAxis": {
        "display": True, "minimum": "auto", "maximum": "auto", "majorUnit": "auto", "minorUnit": "auto",
        "majorTickMark": "none", "minorTickMark": "none", "reverseOrder": False, "logarithmic": False,
        "logarithmicBase": 10, "crossesAt": "automatic", "labelPosition": "nextTo",
        "numberFormat": {"category": "general", "linkedToSource": True},
        "font": {"fontFamily": "Aptos Narrow", "fontSize": 9},
        "majorGridlines": {"enabled": True, "color": "#D9D9D9"}, "minorGridlines": {"enabled": False},
    },
}


def _chart_id() -> str:
    return f"chart-{int(time.time() * 1000)}-{''.join(random.choice(_BASE36) for _ in range(9))}"


def _is_text(model: SheetModel, row: int, col: int) -> bool:
    value: Any = model.value(row, col)
    if value is None or value == "" or isinstance(value, (bool, int, float)):
        return False
    text: str = str(value).strip()
    if text == "":
        return False
    try:
        float(text)
        return False
    except ValueError:
        return True


def _numeric_like(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    if isinstance(value, str):
        text: str = value.strip()
        if text == "":
            return False
        if text.endswith("%"):
            text = text[:-1]
        try:
            float(text)
            return True
        except ValueError:
            return False
    return False


def detect_headers(model: SheetModel, rect: Rect) -> tuple[bool, bool]:
    """Port of ``detectHeaders``: ``(has_row_headers, has_col_headers)``."""
    if rect.rows < 2 or rect.cols < 2:
        return False, False
    rows = list(range(rect.start_row, rect.end_row + 1))
    cols = list(range(rect.start_col, rect.end_col + 1))

    def all_numeric(cells: list[tuple[int, int]]) -> bool:
        non_empty = [model.value(r, c) for r, c in cells if not model.is_empty(r, c)]
        return bool(non_empty) and all(_numeric_like(v) for v in non_empty)

    filled = [c for c in cols[1:] if not model.is_empty(rows[0], c)]
    text_count: int = sum(1 for c in filled if _is_text(model, rows[0], c))
    has_col: bool = bool(filled) and text_count == len(filled)
    if not has_col and text_count > 0:
        has_col = all(all_numeric([(r, c) for c in cols[1:]]) for r in rows[1:])
    filled_rows = [r for r in rows[1:] if not model.is_empty(r, cols[0])]
    text_rows: int = sum(1 for r in filled_rows if _is_text(model, r, cols[0]))
    has_row: bool = bool(filled_rows) and text_rows == len(filled_rows)
    if not has_row and text_rows > 0:
        has_row = all(all_numeric([(r, c) for r in rows[1:]]) for c in cols[1:])
    return has_row, has_col


def default_orientation(rect: Rect | None) -> str:
    """More columns than rows -> series in rows, otherwise in columns."""
    if rect is None:
        return "columns"
    return "rows" if rect.cols > rect.rows else "columns"


def build_series(model: SheetModel, rect: Rect, orientation: str, chart_type: str) -> tuple[list[dict[str, Any]], list[str] | None]:
    """Series and slice labels the UI derives from a data range when a chart is inserted."""
    has_row, has_col = detect_headers(model, rect)
    data_row: int = rect.start_row + 1 if has_col else rect.start_row
    data_col: int = rect.start_col + 1 if has_row else rect.start_col
    count: int = (rect.end_col - data_col + 1) if orientation == "columns" else (rect.end_row - data_row + 1)
    series: list[dict[str, Any]] = []
    for i in range(max(0, count)):
        name: str = ""
        if orientation == "columns":
            letter: str = col_letter(data_col + i)
            data_range: str = (f"={letter}{data_row + 1}" if data_row == rect.end_row
                               else f"={letter}{data_row + 1}:{letter}{rect.end_row + 1}")
            if has_col:
                cell = model.get(rect.start_row, data_col + i)
                name = cell.display_text() if cell else ""
        else:
            row: int = data_row + i
            first, last = col_letter(data_col), col_letter(rect.end_col)
            data_range = f"={first}{row + 1}" if data_col == rect.end_col else f"={first}{row + 1}:{last}{row + 1}"
            if has_row:
                cell = model.get(row, rect.start_col)
                name = cell.display_text() if cell else ""
        entry: dict[str, Any] = {"name": name or f"Series{i + 1}", "dataIndex": i, "dataRange": data_range}
        if chart_type == "waterfall":
            entry["showDataLabels"] = True
        series.append(entry)
    labels: list[str] | None = None
    if chart_type in ("radar", "pie-2d", "pie-doughnut", "funnel"):
        if orientation == "columns" and has_row:
            letter = col_letter(rect.start_col)
            start: int = rect.start_row + 2 if has_col else rect.start_row + 1
            end: int = rect.end_row + 1
            labels = [f"={letter}{start}" if start == end else f"={letter}{start}:{letter}{end}"]
        elif orientation == "rows" and has_col:
            first = col_letter(rect.start_col + 1 if has_row else rect.start_col)
            last = col_letter(rect.end_col)
            header: int = rect.start_row + 1
            labels = [f"={first}{header}" if first == last else f"={first}{header}:{last}{header}"]
    return series, labels


def _normalize_source(text: str) -> tuple[str, str | None, Rect]:
    """Return ``("=Sheet!A1:B2", sheet_name_or_None, rect)`` for a data-range argument."""
    raw: str = (text or "").strip()
    if raw.startswith("="):
        raw = raw[1:]
    sheet: str | None = None
    ref: str = raw
    if "!" in raw:
        prefix, ref = raw.rsplit("!", 1)
        sheet = prefix[1:-1].replace("''", "'") if prefix.startswith("'") and prefix.endswith("'") else prefix
    rect = parse_range(ref, "data_range")
    plain: str = ref.replace("$", "").upper()
    prefix_text: str = raw[: len(raw) - len(ref)] if "!" in raw else ""
    return f"={prefix_text}{plain}", sheet, rect


async def _series_for(model: SheetModel, chart: dict[str, Any], sheet: str | None, rect: Rect, orientation: str) -> None:
    source: SheetModel | None = model
    if sheet is not None and sheet.lower() != model.name.lower():
        source = await model._peer(sheet)  # noqa: SLF001 - same package
        if source is None:
            raise ExcelToolError(f"data_range: there is no sheet named '{sheet}' in this workbook.")
    series, labels = build_series(source or model, rect, orientation, str(chart.get("type")))
    if sheet is not None:
        prefix: str = str(chart.get("dataSource", ""))[1:].rsplit("!", 1)[0] + "!"
        for entry in series:
            entry["dataRange"] = f"={prefix}{entry['dataRange'][1:]}"
        labels = [f"={prefix}{label[1:]}" for label in labels] if labels else labels
    if series:
        chart["series"] = series
    if labels:
        chart["sliceLabels"] = labels
    else:
        chart.pop("sliceLabels", None)


def chart_info(chart: dict[str, Any]) -> dict[str, Any]:
    return {
        "chart_id": chart.get("id"), "type": chart.get("type"), "subtype": chart.get("subType"),
        "title": chart.get("title"), "show_title": chart.get("showTitle"),
        "show_legend": chart.get("showLegend"),
        "legend_position": (chart.get("legendStyle") or {}).get("position"),
        "data_source": chart.get("dataSource"), "orientation": chart.get("dataOrientation"),
        "empty_cell_mode": chart.get("emptyCellMode"), "position": chart.get("position"),
        "series": [{"name": s.get("name"), "data_range": s.get("dataRange")} for s in chart.get("series") or []],
    }


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=additive("Insert Chart"))
    async def insert_chart(
        sheet_id: str,
        chart_type: ChartKind,
        data_range: str,
        subtype: str | None = None,
        title: str | None = None,
    ) -> dict[str, Any]:
        """Insert a chart on a sheet, bound to a data range (Insert tab chart dropdowns).

        - `chart_type`: 'column', 'bar', 'pie', 'doughnut', 'scatter', 'line', 'area',
          'radar', 'funnel', 'treemap', 'sunburst', 'waterfall', 'histogram', 'pareto',
          'box-whisker' or 'combo'.
        - `data_range`: A1 range on this sheet including headers, e.g. 'A1:C5' (a single
          cell expands to the data block around it).
        - `subtype`: column/bar: 'clustered' (default), 'stacked', 'percentStacked';
          scatter: 'scatter-markers-only' (default), 'scatter-smooth-markers',
          'scatter-smooth', 'scatter-line-markers', 'scatter-line'; line: 'line',
          'stacked', 'percentStacked', 'lineWithMarkers', 'stackedWithMarkers',
          'percentStackedWithMarkers'; area: 'area', 'stacked', 'percentStacked'.
        The chart gets the default size and position, the title "Chart Title" (or `title`)
        and one series per data column (or per row when the range is wider than tall).
        Returns the chart id used by the other chart tools.
        """
        kind: str = _TYPE_ALIASES.get(chart_type, chart_type)
        allowed = SUBTYPES.get(kind)
        if subtype is not None:
            if allowed is None:
                raise ExcelToolError(f"subtype: chart type '{chart_type}' has no subtypes; omit it.")
            if subtype not in allowed:
                raise ExcelToolError(f"subtype: '{subtype}' is not valid for {chart_type}; use one of {', '.join(allowed)}.")
        source, _sheet, rect = _normalize_source(data_range)
        model = await SheetModel.load(sheet_id)
        if "!" in source:
            raise ExcelToolError("data_range: give a range on this sheet without a sheet name, e.g. 'A1:C5'.")
        if rect.rows == 1 and rect.cols == 1:
            grown = model.expand_region(rect.start_row, rect.start_col)
            if grown.rows > 1 or grown.cols > 1:
                rect = grown
        chart: dict[str, Any] = {"id": _chart_id(), "type": kind}
        if allowed is not None:
            chart["subType"] = subtype or allowed[0]
        chart.update({
            "position": {"x": 200, "y": 150, "width": 480, "height": 290},
            "title": "Chart Title", "showTitle": True, "showLegend": True,
            "series": [{"name": "Series1", "varyColorsBySlice": True}] if kind in ("pie-2d", "pie-doughnut")
            else [{"name": "Series1"}],
        })
        if kind in _AXIS_TYPES:
            axis = copy.deepcopy(_DEFAULT_AXIS)
            if kind == "scatter":
                axis["categoryAxis"]["majorGridlines"] = {"enabled": True, "color": "#D9D9D9"}
            elif kind in ("pareto", "histogram"):
                axis["categoryAxis"]["gapWidth"] = 0
            chart["axisSettings"] = axis
            chart["dataTable"] = {"enabled": False}
        orientation: str = default_orientation(rect)
        chart["dataSource"] = f"={rect.a1()}"
        chart["dataOrientation"] = orientation
        chart["isDataSourceComplex"] = False
        chart["seriesUserControlled"] = False
        chart["deletedSeries"] = []
        await _series_for(model, chart, None, rect, orientation)
        if title is not None and title.strip():
            chart["title"], chart["titleUserEdited"] = title.strip(), True
        model.items("charts").append(chart)
        await model.save_metadata()
        return {"sheet_id": sheet_id, **chart_info(chart)}

    @mcp.tool(annotations=destructive("Update Chart"))
    async def update_chart(
        sheet_id: str,
        chart_id: str,
        title: str | None = None,
        show_title: bool | None = None,
        data_range: str | None = None,
        show_legend: bool | None = None,
        legend_position: Literal["top", "bottom", "left", "right", "topRight"] | None = None,
        orientation: Literal["columns", "rows"] | None = None,
        empty_cell_mode: Literal["gaps", "zero", "connect"] | None = None,
    ) -> dict[str, Any]:
        """Change an existing chart's settings (Chart tab and chart sidebar). Pass only what changes.

        - `title`: new title text. `show_title`: false hides the title ("None"), true shows it.
        - `data_range`: the range the chart is bound to, e.g. 'A1:D10' or 'Sheet1!A1:D10';
          the series are rebuilt from it and the orientation resets to the default.
        - `show_legend`: false hides the legend. `legend_position` ('top', 'bottom', 'left',
          'right', 'topRight') shows the legend at that position.
        - `orientation`: 'rows' or 'columns' - Switch Row/Column: whether series are read
          from the range's rows or columns.
        - `empty_cell_mode`: how empty cells are drawn - 'gaps', 'zero' or 'connect'.
        """
        given = (title, show_title, data_range, show_legend, legend_position, orientation, empty_cell_mode)
        if all(v is None for v in given):
            raise ExcelToolError("Pass at least one setting to change.")
        model = await SheetModel.load(sheet_id)
        chart = model.find_item("charts", chart_id, "chart_id", "chart")
        if title is not None:
            chart["title"], chart["titleUserEdited"] = title, True
        if show_title is not None:
            chart["showTitle"] = show_title
            if show_title:
                style: dict[str, Any] = chart.get("titleStyle") or {}
                chart["titleStyle"] = {**style, "position": style.get("position") or "above"}
        if data_range is not None:
            source, sheet, rect = _normalize_source(data_range)
            chart["dataSource"] = source
            chart["dataOrientation"] = default_orientation(rect)
            if not chart.get("seriesUserControlled"):
                await _series_for(model, chart, sheet, rect, chart["dataOrientation"])
        if orientation is not None and chart.get("dataOrientation") != orientation:
            chart["dataOrientation"] = orientation
            current = str(chart.get("dataSource") or "")
            if current and not chart.get("seriesUserControlled"):
                _src, sheet, rect = _normalize_source(current)
                await _series_for(model, chart, sheet, rect, orientation)
        if show_legend is False:
            chart["showLegend"] = False
        if legend_position is not None or show_legend is True:
            existing: dict[str, Any] = chart.get("legendStyle") or {}
            chart["showLegend"] = True
            chart["legendStyle"] = {
                **existing, "position": legend_position or existing.get("position") or "right",
                "overlay": False if legend_position is not None else bool(existing.get("overlay", False)),
            }
        if empty_cell_mode is not None:
            chart["emptyCellMode"] = empty_cell_mode
        await model.save_metadata()
        return {"sheet_id": sheet_id, **chart_info(chart)}

    @mcp.tool(annotations=destructive("Delete Chart"))
    async def delete_chart(sheet_id: str, chart_id: str) -> dict[str, Any]:
        """Remove a chart from its sheet (select it and press Delete, or Delete Chart)."""
        model = await SheetModel.load(sheet_id)
        chart = model.find_item("charts", chart_id, "chart_id", "chart")
        model.meta["charts"] = [c for c in model.meta.get("charts") or [] if c is not chart]
        await model.save_metadata()
        return {"sheet_id": sheet_id, "deleted": chart_id, "remaining_charts": len(model.meta["charts"])}

    @mcp.tool(annotations=additive("Duplicate Chart"))
    async def duplicate_chart(sheet_id: str, chart_id: str) -> dict[str, Any]:
        """Copy a chart on the same sheet (chart context menu > Copy, then Paste).

        The copy is identical but offset 20 pixels right and down. Returns the new chart id.
        """
        model = await SheetModel.load(sheet_id)
        chart = model.find_item("charts", chart_id, "chart_id", "chart")
        clone: dict[str, Any] = copy.deepcopy(chart)
        clone["id"] = _chart_id()
        clone["position"] = {**chart["position"], "x": chart["position"]["x"] + 20, "y": chart["position"]["y"] + 20}
        model.items("charts").append(clone)
        await model.save_metadata()
        return {"sheet_id": sheet_id, "copied_from": chart_id, **chart_info(clone)}

    @mcp.tool(annotations=destructive("Move Chart to Sheet"))
    async def move_chart_to_sheet(sheet_id: str, chart_id: str, target_sheet_id: str) -> dict[str, Any]:
        """Move a chart to another sheet of the same workbook (chart context menu > Move Chart).

        The chart keeps its id. Its data source and series ranges are prefixed with the
        original sheet's name (e.g. '=Sheet1!A1:C5') so it still reads the same data.
        """
        if sheet_id == target_sheet_id:
            raise ExcelToolError("target_sheet_id: the chart is already on that sheet.")
        model = await SheetModel.load(sheet_id)
        chart = model.find_item("charts", chart_id, "chart_id", "chart")
        target = await SheetModel.load(target_sheet_id)
        if target.workbook_id != model.workbook_id:
            raise ExcelToolError("target_sheet_id: the target sheet belongs to a different workbook.")
        prefix: str = f"'{model.name}'!" if " " in model.name else f"{model.name}!"

        def qualify(ref: Any) -> Any:
            if not ref or "!" in str(ref):
                return ref
            text: str = str(ref)
            return f"={prefix}{text[1:] if text.startswith('=') else text}"

        moved: dict[str, Any] = {
            **chart, "dataSource": qualify(chart.get("dataSource")),
            "series": [{**s, "dataRange": qualify(s.get("dataRange"))} if s.get("dataRange") else dict(s)
                       for s in chart.get("series") or []],
        }
        if moved.get("dataSource") is None:
            moved.pop("dataSource", None)
        model.meta["charts"] = [c for c in model.meta.get("charts") or [] if c is not chart]
        target.items("charts").append(moved)
        await model.save_metadata()
        await target.save_metadata()
        return {"moved_from_sheet_id": sheet_id, "sheet_id": target_sheet_id, "sheet_name": target.name,
                **chart_info(moved)}
