"""Service layer for importing workbooks from uploaded files."""

import io
import json

import openpyxl
from openpyxl.styles import PatternFill, Side
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.cell import Cell
from app.models.cell_format import CellFormat
from app.models.col_metadata import ColMetadata
from app.models.row_metadata import RowMetadata
from app.models.sheet import Sheet
from app.models.workbook import Workbook
from app.utils.cell_utils import calculate_format_hash


def _extract_format_data(xlsx_cell: openpyxl.cell.cell.Cell) -> dict | None:
    """Extract formatting from an openpyxl cell into our format_data dict."""
    fmt: dict = {}
    has_format: bool = False

    # Font
    font = xlsx_cell.font
    if font:
        font_dict: dict = {}
        if font.name and font.name != "Calibri":
            font_dict["name"] = font.name
        elif font.name:
            font_dict["name"] = font.name
        if font.size and font.size != 11:
            font_dict["size"] = font.size
        elif font.size:
            font_dict["size"] = font.size
        if font.bold:
            font_dict["bold"] = True
            has_format = True
        if font.italic:
            font_dict["italic"] = True
            has_format = True
        if font.underline:
            font_dict["underline"] = True
            has_format = True
        if font.strikethrough:
            font_dict["strikethrough"] = True
            has_format = True
        if font.color and font.color.rgb and font.color.rgb != "00000000":
            rgb_str: str = str(font.color.rgb)
            if len(rgb_str) == 8:
                rgb_str = rgb_str[2:]  # Strip alpha
            font_dict["color"] = f"#{rgb_str}"
            if rgb_str.upper() != "000000":
                has_format = True
        if font_dict:
            fmt["font"] = font_dict

    # Fill
    fill = xlsx_cell.fill
    if fill and isinstance(fill, PatternFill) and fill.fgColor:
        fill_color = fill.fgColor
        if fill_color.rgb and str(fill_color.rgb) not in ("00000000", "0"):
            rgb_str = str(fill_color.rgb)
            if len(rgb_str) == 8:
                rgb_str = rgb_str[2:]
            fmt["fill"] = {
                "type": fill.patternType or "solid",
                "color": f"#{rgb_str}",
            }
            has_format = True

    # Border
    border = xlsx_cell.border
    if border:
        border_dict: dict = {}
        for side_name in ("top", "right", "bottom", "left"):
            side: Side | None = getattr(border, side_name, None)
            if side and side.style:
                color_val: str = "000000"
                if side.color and side.color.rgb:
                    c_str: str = str(side.color.rgb)
                    if len(c_str) == 8:
                        c_str = c_str[2:]
                    color_val = c_str
                border_dict[side_name] = {
                    "style": side.style,
                    "color": f"#{color_val}",
                }
                has_format = True
        if border_dict:
            fmt["border"] = border_dict

    # Alignment
    alignment = xlsx_cell.alignment
    if alignment:
        align_dict: dict = {}
        if alignment.horizontal:
            align_dict["horizontal"] = alignment.horizontal
        if alignment.vertical and alignment.vertical != "bottom":
            align_dict["vertical"] = alignment.vertical
        if alignment.wrap_text:
            align_dict["wrapText"] = True
            has_format = True
        if alignment.text_rotation:
            align_dict["textRotation"] = alignment.text_rotation
            has_format = True
        if alignment.indent:
            align_dict["indent"] = alignment.indent
            has_format = True
        if align_dict:
            fmt["alignment"] = align_dict
            if alignment.horizontal or (
                alignment.vertical and alignment.vertical != "bottom"
            ):
                has_format = True

    # Number format
    if xlsx_cell.number_format and xlsx_cell.number_format != "General":
        fmt["numberFormat"] = xlsx_cell.number_format
        has_format = True

    if not has_format:
        return None
    return fmt


def _get_or_create_format(
    db: Session,
    format_data: dict,
    format_cache: dict[str, str],
) -> str:
    """Get or create a CellFormat, returning the format_hash."""
    fhash: str = calculate_format_hash(format_data)
    if fhash in format_cache:
        return fhash

    existing: CellFormat | None = db.execute(
        select(CellFormat).where(CellFormat.format_hash == fhash)
    ).scalars().first()
    if existing:
        existing.reference_count += 1
        format_cache[fhash] = fhash
        return fhash

    new_fmt = CellFormat(
        format_hash=fhash,
        format_data=json.dumps(format_data, sort_keys=True),
        reference_count=1,
    )
    db.add(new_fmt)
    db.flush()
    format_cache[fhash] = fhash
    return fhash


def _detect_data_type(cell: openpyxl.cell.cell.Cell) -> str:
    """Map openpyxl cell type to our data_type enum."""
    if cell.data_type == "f":
        return "formula"
    if cell.data_type == "n":
        return "number"
    if cell.data_type == "b":
        return "boolean"
    if cell.data_type == "d":
        return "date"
    if cell.data_type == "e":
        return "error"
    return "string"


def import_xlsx(
    db: Session,
    file_bytes: bytes,
    filename: str,
    owner_id: int,
) -> Workbook:
    """Parse an .xlsx file and create a Workbook with sheets, cells, and formatting."""
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=False)

    # Derive title from filename
    title: str = filename
    if title.lower().endswith(".xlsx"):
        title = title[:-5]
    if not title:
        title = "Imported Spreadsheet"

    workbook = Workbook(title=title, owner_id=owner_id)
    db.add(workbook)
    db.flush()

    sheet_id_map: dict[str, str] = {}
    first_sheet_id: str | None = None
    format_cache: dict[str, str] = {}

    for idx, ws in enumerate(wb.worksheets):
        sheet = Sheet(
            workbook_id=workbook.id,
            name=ws.title or f"Sheet{idx + 1}",
            sheet_index=idx,
        )

        # Import freeze panes
        if ws.freeze_panes:
            from openpyxl.utils import column_index_from_string

            freeze_ref: str = ws.freeze_panes
            col_letters: str = "".join(c for c in freeze_ref if c.isalpha())
            row_digits: str = "".join(c for c in freeze_ref if c.isdigit())
            if col_letters:
                sheet.frozen_cols = column_index_from_string(col_letters) - 1
            if row_digits:
                sheet.frozen_rows = int(row_digits) - 1

        db.add(sheet)
        db.flush()

        if first_sheet_id is None:
            first_sheet_id = sheet.id
        sheet_id_map[ws.title or f"Sheet{idx + 1}"] = sheet.id

        # Import row metadata (heights, hidden)
        row_meta_to_add: list[RowMetadata] = []
        for row_num, rd in ws.row_dimensions.items():
            if isinstance(row_num, int) and (rd.height or rd.hidden):
                rm = RowMetadata(
                    sheet_id=sheet.id,
                    row=row_num - 1,
                    height=int(rd.height) if rd.height else None,
                    is_hidden=bool(rd.hidden),
                )
                row_meta_to_add.append(rm)
        if row_meta_to_add:
            db.add_all(row_meta_to_add)

        # Import column metadata (widths, hidden)
        col_meta_to_add: list[ColMetadata] = []
        for col_key, cd in ws.column_dimensions.items():
            if cd.width or cd.hidden:
                from openpyxl.utils import column_index_from_string

                meta_col_idx: int = column_index_from_string(str(col_key)) - 1
                cm = ColMetadata(
                    sheet_id=sheet.id,
                    col=meta_col_idx,
                    width=int(cd.width * 7.5) if cd.width else None,
                    is_hidden=bool(cd.hidden),
                )
                col_meta_to_add.append(cm)
        if col_meta_to_add:
            db.add_all(col_meta_to_add)

        # Import cells with formatting
        # Phase 1: Extract all cell data and collect unique formats
        cells_to_add: list[Cell] = []
        unique_formats: dict[str, dict] = {}
        format_usage_counts: dict[str, int] = {}
        cell_data_list: list[tuple[int, int, str | None, str | None, str, dict | None, str | None]] = []

        for row_cells in ws.iter_rows():
            for xlsx_cell in row_cells:
                has_value: bool = (
                    xlsx_cell.value is not None or xlsx_cell.data_type == "f"
                )
                fmt_data: dict | None = _extract_format_data(xlsx_cell)

                if not has_value and not fmt_data:
                    continue

                row_idx: int = xlsx_cell.row - 1
                col_idx: int = xlsx_cell.column - 1

                formula_str: str | None = None
                value_str: str | None = None

                if xlsx_cell.data_type == "f":
                    formula_val = xlsx_cell.value
                    if isinstance(formula_val, str) and formula_val.startswith("="):
                        formula_str = formula_val
                    else:
                        formula_str = (
                            f"={formula_val}" if formula_val else None
                        )
                    value_str = (
                        str(xlsx_cell.value)
                        if xlsx_cell.value is not None
                        else None
                    )
                elif xlsx_cell.value is not None:
                    value_str = str(xlsx_cell.value)

                data_type: str = _detect_data_type(xlsx_cell)

                # Collect unique format hashes and count usage per hash
                if fmt_data:
                    fhash: str = calculate_format_hash(fmt_data)
                    format_usage_counts[fhash] = format_usage_counts.get(fhash, 0) + 1
                    if fhash not in format_cache and fhash not in unique_formats:
                        unique_formats[fhash] = fmt_data

                hyperlink_str: str | None = None
                if xlsx_cell.hyperlink and xlsx_cell.hyperlink.target:
                    hyperlink_str = xlsx_cell.hyperlink.target

                cell_data_list.append((row_idx, col_idx, value_str, formula_str, data_type, fmt_data, hyperlink_str))

        # Phase 2: Batch-load existing formats from DB
        if unique_formats:
            format_hashes_to_check: list[str] = list(unique_formats.keys())
            existing_formats: list[CellFormat] = list(
                db.execute(
                    select(CellFormat).where(CellFormat.format_hash.in_(format_hashes_to_check))
                ).scalars().all()
            )
            for existing_fmt in existing_formats:
                existing_fmt.reference_count += format_usage_counts.get(existing_fmt.format_hash, 1)
                format_cache[existing_fmt.format_hash] = existing_fmt.format_hash

            # Create missing formats in batch
            new_formats: list[CellFormat] = []
            for fhash_key, fmt_data_val in unique_formats.items():
                if fhash_key not in format_cache:
                    new_fmt = CellFormat(
                        format_hash=fhash_key,
                        format_data=json.dumps(fmt_data_val, sort_keys=True),
                        reference_count=format_usage_counts.get(fhash_key, 1),
                    )
                    new_formats.append(new_fmt)
                    format_cache[fhash_key] = fhash_key
            if new_formats:
                db.add_all(new_formats)
                db.flush()

        # Phase 3: Build cell objects using cached format hashes
        for row_idx, col_idx, value_str, formula_str, data_type, fmt_data, hyperlink_str in cell_data_list:
            format_hash: str | None = None
            if fmt_data:
                format_hash = calculate_format_hash(fmt_data)

            cell = Cell(
                sheet_id=sheet.id,
                row=row_idx,
                col=col_idx,
                value=value_str,
                formula=formula_str,
                data_type=data_type,
                format_hash=format_hash,
                hyperlink=hyperlink_str,
            )
            cells_to_add.append(cell)

        if cells_to_add:
            db.add_all(cells_to_add)
            db.flush()

    # Set active sheet
    active_sheet_name: str | None = wb.active.title if wb.active else None
    if active_sheet_name and active_sheet_name in sheet_id_map:
        workbook.active_sheet_id = sheet_id_map[active_sheet_name]
    elif first_sheet_id:
        workbook.active_sheet_id = first_sheet_id

    db.commit()
    db.refresh(workbook)
    return workbook
