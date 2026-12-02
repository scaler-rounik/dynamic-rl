"""Service layer for exporting workbooks to various formats."""

import csv
import io
import json
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.cell import Cell
from app.models.cell_format import CellFormat
from app.models.col_metadata import ColMetadata
from app.models.row_metadata import RowMetadata
from app.models.sheet import Sheet
from app.models.workbook import Workbook
from app.services import workbook_service

ExportFormat = Literal["xlsx", "pdf", "csv-utf8", "csv", "ods"]



# The PDF core fonts (Helvetica) only encode latin-1, and fpdf raises on anything else, so a
# cell with an em dash, a curly quote or a tickmark (e.g. "⌐") made the whole export fail.
# Map the common typographic characters to their latin-1 look-alikes and replace the rest.
_PDF_MAP = str.maketrans({
    "\u2014": "-", "\u2013": "-", "\u2212": "-", "\u2018": "'", "\u2019": "'", "\u201c": '"',
    "\u201d": '"', "\u2026": "...", "\u2022": "*", "\u2713": "v", "\u2714": "v", "\u2310": "~",
    "\u00a0": " ", "\u2192": "->", "\u2190": "<-", "\u2264": "<=", "\u2265": ">=", "\u2248": "~",
    "\u20ac": "EUR ", "\u00d7": "x",
})


def _pdf_safe(text: str) -> str:
    """Return text the PDF core fonts can encode (latin-1), keeping it readable."""
    return text.translate(_PDF_MAP).encode("latin-1", "replace").decode("latin-1")

def _get_sheet_cells(db: Session, sheet_id: str) -> list[Cell]:
    """Load all cells for a sheet ordered by row, col."""
    stmt = (
        select(Cell)
        .where(Cell.sheet_id == sheet_id)
        .order_by(Cell.row, Cell.col)
    )
    return list(db.execute(stmt).scalars().all())


def _get_format_map(db: Session, format_hashes: set[str]) -> dict[str, dict]:
    """Load CellFormat data by hashes, return {hash: parsed_dict}."""
    if not format_hashes:
        return {}
    stmt = select(CellFormat).where(CellFormat.format_hash.in_(format_hashes))
    formats: list[CellFormat] = list(db.execute(stmt).scalars().all())
    result: dict[str, dict] = {}
    for fmt in formats:
        try:
            result[fmt.format_hash] = json.loads(fmt.format_data)
        except (json.JSONDecodeError, TypeError):
            pass
    return result


def _get_row_metadata(db: Session, sheet_id: str) -> list[RowMetadata]:
    """Load row metadata for a sheet."""
    stmt = select(RowMetadata).where(RowMetadata.sheet_id == sheet_id)
    return list(db.execute(stmt).scalars().all())


def _get_col_metadata(db: Session, sheet_id: str) -> list[ColMetadata]:
    """Load column metadata for a sheet."""
    stmt = select(ColMetadata).where(ColMetadata.sheet_id == sheet_id)
    return list(db.execute(stmt).scalars().all())


def _cell_value(cell: Cell) -> str | float | bool | None:
    """Convert a Cell to a Python value based on data_type."""
    if cell.value is None:
        return None
    if cell.data_type == "number":
        try:
            return float(cell.value)
        except (ValueError, TypeError):
            return cell.value
    if cell.data_type == "boolean":
        return cell.value.upper() == "TRUE"
    if cell.data_type == "formula":
        return cell.formula or cell.value
    return cell.value


def _build_grid(
    cells: list[Cell],
) -> tuple[list[list[str | float | bool | None]], int, int]:
    """Build a 2D grid from sparse cells."""
    if not cells:
        return [], 0, 0
    max_row: int = max(c.row for c in cells) + 1
    max_col: int = max(c.col for c in cells) + 1
    grid: list[list[str | float | bool | None]] = [
        [None] * max_col for _ in range(max_row)
    ]
    for cell in cells:
        grid[cell.row][cell.col] = _cell_value(cell)
    return grid, max_row, max_col


def _col_letter(col_index: int) -> str:
    """Convert 0-based column index to Excel-style letter."""
    result: str = ""
    n: int = col_index
    while True:
        result = chr(ord("A") + (n % 26)) + result
        n = n // 26 - 1
        if n < 0:
            break
    return result


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """Convert '#RRGGBB' to (r, g, b) tuple."""
    h: str = hex_color.lstrip("#")
    if len(h) == 6:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return 0, 0, 0


def _apply_openpyxl_format(
    ws_cell: "object",
    fmt: dict,
) -> None:
    """Apply format_data dict to an openpyxl cell."""
    from openpyxl.styles import (
        Alignment,
        Border,
        Font,
        PatternFill,
        Side,
    )

    font_data: dict = fmt.get("font", {})
    if font_data:
        ws_cell.font = Font(  # type: ignore[attr-defined]
            name=font_data.get("name", "Calibri"),
            size=font_data.get("size", 11),
            bold=font_data.get("bold", False),
            italic=font_data.get("italic", False),
            underline="single" if font_data.get("underline") else None,
            strike=font_data.get("strikethrough", False),
            color=font_data.get("color", "000000").lstrip("#"),
        )

    fill_data: dict = fmt.get("fill", {})
    if fill_data and fill_data.get("color"):
        color_str: str = fill_data["color"].lstrip("#")
        if color_str and color_str.upper() != "FFFFFF":
            ws_cell.fill = PatternFill(  # type: ignore[attr-defined]
                start_color=color_str,
                end_color=color_str,
                fill_type=fill_data.get("type", "solid"),
            )

    border_data: dict = fmt.get("border", {})
    if border_data:
        sides: dict[str, Side] = {}
        for side_name in ("top", "right", "bottom", "left"):
            side_info: dict = border_data.get(side_name, {})
            if side_info and side_info.get("style"):
                sides[side_name] = Side(
                    style=side_info["style"],
                    color=side_info.get("color", "000000").lstrip("#"),
                )
        if sides:
            ws_cell.border = Border(**sides)  # type: ignore[attr-defined]

    align_data: dict = fmt.get("alignment", {})
    if align_data:
        ws_cell.alignment = Alignment(  # type: ignore[attr-defined]
            horizontal=align_data.get("horizontal"),
            vertical=align_data.get("vertical"),
            wrap_text=align_data.get("wrapText", False),
            text_rotation=align_data.get("textRotation", 0),
            indent=align_data.get("indent", 0),
        )

    num_fmt: str | None = fmt.get("numberFormat")
    if num_fmt and num_fmt != "General":
        ws_cell.number_format = num_fmt  # type: ignore[attr-defined]


def export_xlsx(db: Session, workbook_id: str) -> tuple[bytes, str]:
    """Export workbook as .xlsx with formatting, row/col metadata."""
    import openpyxl
    from openpyxl.utils import get_column_letter

    workbook: Workbook | None = workbook_service.get_workbook_with_sheets(
        db, workbook_id
    )
    if not workbook:
        raise ValueError(f"Workbook {workbook_id} not found")

    wb = openpyxl.Workbook()
    if wb.worksheets:
        wb.remove(wb.worksheets[0])

    sheets: list[Sheet] = [s for s in workbook.sheets if not s.is_deleted]
    if not sheets:
        wb.create_sheet("Sheet1")
    else:
        for sheet in sheets:
            ws = wb.create_sheet(title=sheet.name)

            # Load cells and formats
            cells: list[Cell] = _get_sheet_cells(db, sheet.id)
            format_hashes: set[str] = {
                c.format_hash for c in cells if c.format_hash
            }
            format_map: dict[str, dict] = _get_format_map(db, format_hashes)

            # Write cell values + formatting
            for cell in cells:
                val = _cell_value(cell)
                ws_cell = ws.cell(
                    row=cell.row + 1, column=cell.col + 1, value=val
                )
                if cell.format_hash and cell.format_hash in format_map:
                    _apply_openpyxl_format(ws_cell, format_map[cell.format_hash])
                if cell.hyperlink:
                    ws_cell.hyperlink = cell.hyperlink

            # Apply row metadata (heights, hidden)
            row_meta: list[RowMetadata] = _get_row_metadata(db, sheet.id)
            for rm in row_meta:
                rd = ws.row_dimensions[rm.row + 1]
                if rm.height is not None:
                    rd.height = rm.height
                if rm.is_hidden:
                    rd.hidden = True

            # Apply column metadata (widths, hidden)
            col_meta: list[ColMetadata] = _get_col_metadata(db, sheet.id)
            for cm in col_meta:
                col_letter: str = get_column_letter(cm.col + 1)
                cd = ws.column_dimensions[col_letter]
                if cm.width is not None:
                    cd.width = cm.width / 7.5  # px to approx Excel units
                if cm.is_hidden:
                    cd.hidden = True

            # Freeze panes
            if sheet.frozen_rows > 0 or sheet.frozen_cols > 0:
                freeze_cell: str = (
                    f"{get_column_letter(sheet.frozen_cols + 1)}"
                    f"{sheet.frozen_rows + 1}"
                )
                ws.freeze_panes = freeze_cell

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    title: str = workbook.title or "Untitled Spreadsheet"
    return buf.getvalue(), title


def export_pdf(db: Session, workbook_id: str) -> tuple[bytes, str]:
    """Export active sheet as PDF with formatting."""
    from fpdf import FPDF

    workbook: Workbook | None = workbook_service.get_workbook_with_sheets(
        db, workbook_id
    )
    if not workbook:
        raise ValueError(f"Workbook {workbook_id} not found")

    active_sheet: Sheet | None = None
    sheets: list[Sheet] = [s for s in workbook.sheets if not s.is_deleted]
    for s in sheets:
        if s.id == workbook.active_sheet_id:
            active_sheet = s
            break
    if active_sheet is None and sheets:
        active_sheet = sheets[0]
    if active_sheet is None:
        raise ValueError("No sheets in workbook")

    cells: list[Cell] = _get_sheet_cells(db, active_sheet.id)

    # Load formats for coloring
    format_hashes: set[str] = {c.format_hash for c in cells if c.format_hash}
    format_map: dict[str, dict] = _get_format_map(db, format_hashes)

    # Build cell-to-format lookup
    cell_fmt: dict[tuple[int, int], dict] = {}
    for cell in cells:
        if cell.format_hash and cell.format_hash in format_map:
            cell_fmt[(cell.row, cell.col)] = format_map[cell.format_hash]

    grid, max_row, max_col = _build_grid(cells)

    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.add_page()
    pdf.set_font("Helvetica", size=8)

    if max_col == 0:
        pdf.cell(0, 10, text="Empty sheet")
        buf = io.BytesIO()
        pdf.output(buf)
        buf.seek(0)
        title: str = workbook.title or "Untitled Spreadsheet"
        return buf.getvalue(), title

    page_width: float = pdf.w - 20
    col_width: float = min(page_width / (max_col + 1), 40.0)
    row_height: float = 6.0

    # Header row
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_fill_color(230, 230, 230)
    pdf.cell(col_width, row_height, "", border=1, fill=True)
    for c in range(max_col):
        pdf.cell(
            col_width, row_height, _col_letter(c), border=1, align="C", fill=True
        )
    pdf.ln()

    # Data rows with fill colors
    for r in range(max_row):
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_fill_color(230, 230, 230)
        pdf.cell(
            col_width, row_height, str(r + 1), border=1, align="C", fill=True
        )

        for c in range(max_col):
            val = grid[r][c] if r < len(grid) and c < len(grid[r]) else None
            text: str = str(val) if val is not None else ""

            fmt = cell_fmt.get((r, c), {})
            fill_data: dict = fmt.get("fill", {})
            fill_color_hex: str = fill_data.get("color", "")
            has_fill: bool = bool(
                fill_color_hex
                and fill_color_hex.upper().lstrip("#") != "FFFFFF"
            )
            if has_fill:
                rgb = _hex_to_rgb(fill_color_hex)
                pdf.set_fill_color(*rgb)

            font_data: dict = fmt.get("font", {})
            style: str = ""
            if font_data.get("bold"):
                style += "B"
            if font_data.get("italic"):
                style += "I"
            pdf.set_font("Helvetica", style, 8)

            font_color: str = font_data.get("color", "#000000")
            fr, fg, fb = _hex_to_rgb(font_color)
            pdf.set_text_color(fr, fg, fb)

            pdf.cell(
                col_width,
                row_height,
                _pdf_safe(text[:20]),
                border=1,
                fill=has_fill,
            )

            # Reset
            pdf.set_text_color(0, 0, 0)
            pdf.set_fill_color(255, 255, 255)
        pdf.ln()

    buf = io.BytesIO()
    pdf.output(buf)
    buf.seek(0)
    title = workbook.title or "Untitled Spreadsheet"
    return buf.getvalue(), title


def export_csv(
    db: Session, workbook_id: str, utf8_bom: bool = False
) -> tuple[bytes, str]:
    """Export active sheet as CSV."""
    workbook: Workbook | None = workbook_service.get_workbook_with_sheets(
        db, workbook_id
    )
    if not workbook:
        raise ValueError(f"Workbook {workbook_id} not found")

    active_sheet: Sheet | None = None
    sheets: list[Sheet] = [s for s in workbook.sheets if not s.is_deleted]
    for s in sheets:
        if s.id == workbook.active_sheet_id:
            active_sheet = s
            break
    if active_sheet is None and sheets:
        active_sheet = sheets[0]
    if active_sheet is None:
        raise ValueError("No sheets in workbook")

    cells: list[Cell] = _get_sheet_cells(db, active_sheet.id)
    grid, max_row, max_col = _build_grid(cells)

    string_buf = io.StringIO()
    writer = csv.writer(string_buf)
    for r in range(max_row):
        row_data: list[str] = []
        for c in range(max_col):
            val = grid[r][c] if r < len(grid) and c < len(grid[r]) else None
            row_data.append(str(val) if val is not None else "")
        writer.writerow(row_data)

    csv_text: str = string_buf.getvalue()
    if utf8_bom:
        csv_bytes: bytes = ("\ufeff" + csv_text).encode("utf-8")
    else:
        csv_bytes = csv_text.encode("utf-8")

    title: str = workbook.title or "Untitled Spreadsheet"
    return csv_bytes, title


def export_ods(db: Session, workbook_id: str) -> tuple[bytes, str]:
    """Export workbook as ODS with formatting."""
    from odf.opendocument import OpenDocumentSpreadsheet
    from odf.style import Style, TableCellProperties, TextProperties
    from odf.table import Table, TableCell, TableColumn, TableRow
    from odf.text import P

    workbook: Workbook | None = workbook_service.get_workbook_with_sheets(
        db, workbook_id
    )
    if not workbook:
        raise ValueError(f"Workbook {workbook_id} not found")

    doc = OpenDocumentSpreadsheet()
    style_counter: int = 0

    sheets: list[Sheet] = [s for s in workbook.sheets if not s.is_deleted]
    if not sheets:
        table = Table(name="Sheet1")
        doc.spreadsheet.addElement(table)
    else:
        for sheet in sheets:
            table = Table(name=sheet.name)

            # Column widths
            col_meta: list[ColMetadata] = _get_col_metadata(db, sheet.id)
            col_width_map: dict[int, int] = {
                cm.col: cm.width for cm in col_meta if cm.width is not None
            }
            max_col_meta: int = max(col_width_map.keys()) + 1 if col_width_map else 0
            for _c in range(max_col_meta):
                tc = TableColumn()
                table.addElement(tc)

            cells_list: list[Cell] = _get_sheet_cells(db, sheet.id)
            format_hashes: set[str] = {
                c.format_hash for c in cells_list if c.format_hash
            }
            fmt_map: dict[str, dict] = _get_format_map(db, format_hashes)

            grid, max_row, max_col = _build_grid(cells_list)
            # Build cell-to-format lookup
            cell_format_lookup: dict[tuple[int, int], dict] = {}
            for cell in cells_list:
                if cell.format_hash and cell.format_hash in fmt_map:
                    cell_format_lookup[(cell.row, cell.col)] = fmt_map[
                        cell.format_hash
                    ]

            for r in range(max_row):
                tr = TableRow()
                for c in range(max_col):
                    val = (
                        grid[r][c]
                        if r < len(grid) and c < len(grid[r])
                        else None
                    )
                    fmt = cell_format_lookup.get((r, c), {})

                    # Create style for formatted cells
                    cell_style_name: str | None = None
                    if fmt:
                        style_counter += 1
                        cell_style_name = f"ce{style_counter}"
                        s = Style(name=cell_style_name, family="table-cell")
                        fill_data: dict = fmt.get("fill", {})
                        if fill_data.get("color"):
                            s.addElement(
                                TableCellProperties(
                                    backgroundcolor=fill_data["color"]
                                )
                            )
                        font_data: dict = fmt.get("font", {})
                        if font_data:
                            tp_kwargs: dict[str, str] = {}
                            if font_data.get("bold"):
                                tp_kwargs["fontweight"] = "bold"
                            if font_data.get("italic"):
                                tp_kwargs["fontstyle"] = "italic"
                            if font_data.get("color"):
                                tp_kwargs["color"] = font_data["color"]
                            if font_data.get("size"):
                                tp_kwargs["fontsize"] = f"{font_data['size']}pt"
                            if tp_kwargs:
                                s.addElement(TextProperties(**tp_kwargs))
                        doc.automaticstyles.addElement(s)

                    tc = TableCell()
                    if cell_style_name:
                        tc.setAttribute("stylename", cell_style_name)
                    if val is not None:
                        if isinstance(val, (int, float)):
                            tc.setAttribute("valuetype", "float")
                            tc.setAttribute("value", str(val))
                        else:
                            tc.setAttribute("valuetype", "string")
                        tc.addElement(P(text=str(val)))
                    tr.addElement(tc)
                table.addElement(tr)
            doc.spreadsheet.addElement(table)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    title: str = workbook.title or "Untitled Spreadsheet"
    return buf.getvalue(), title
