"""Turn an attachment's bytes into something an agent can read.

The evidence of the mailbox is mostly attached files - PDF returns and notices, Excel workbooks,
Word memos, a few photographs. A model cannot read those as base64, so ``get_attachment``
returns their text: PDF text page by page, every sheet of a workbook as rows of cells, a Word
document's paragraphs and tables, text files decoded. Images have no text; the tool hands
them over as an image block instead.

Nothing here writes to disk or calls out; it works on the bytes the backend returned.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import date, datetime, time
from typing import Any
from xml.etree import ElementTree

_TEXT_MIME_TYPES = {
    "application/json", "application/xml", "application/csv", "application/x-csv",
    "application/javascript", "application/x-yaml", "application/yaml", "message/rfc822",
    "application/x-ndjson", "application/sql",
}
_TEXT_EXTENSIONS = {
    "txt", "csv", "tsv", "json", "xml", "html", "htm", "md", "log", "yaml", "yml", "eml", "ics", "ini", "sql",
}
_IMAGE_FORMATS = {"png": "png", "jpg": "jpeg", "jpeg": "jpeg", "gif": "gif", "webp": "webp", "bmp": "bmp"}
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def extension(filename: str) -> str:
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


def kind_of(filename: str, mime_type: str, content: bytes) -> str:
    """One of ``text``, ``pdf``, ``spreadsheet``, ``document``, ``image``, ``binary``."""
    ext, mime = extension(filename), (mime_type or "").lower()
    if content[:5] == b"%PDF-" or mime == "application/pdf" or ext == "pdf":
        return "pdf"
    if content[:4] == b"PK\x03\x04":
        if ext in ("xlsx", "xlsm") or "spreadsheetml" in mime:
            return "spreadsheet"
        if ext == "docx" or "wordprocessingml" in mime:
            return "document"
    if mime.startswith("image/") or ext in _IMAGE_FORMATS:
        return "image"
    if mime.startswith("text/") or mime in _TEXT_MIME_TYPES or ext in _TEXT_EXTENSIONS:
        return "text"
    return "binary"


def image_format(filename: str, mime_type: str, content: bytes) -> str:
    """Format name for an MCP image block (``png``, ``jpeg``, ...)."""
    if content[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if content[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if content[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp"
    mime = (mime_type or "").lower()
    if mime.startswith("image/"):
        return mime.split("/", 1)[1].split(";")[0].strip() or "png"
    return _IMAGE_FORMATS.get(extension(filename), "png")


def image_size(content: bytes) -> tuple[int, int] | None:
    """Pixel width and height of a PNG / GIF / JPEG, when they can be read from the header."""
    try:
        if content[:8] == b"\x89PNG\r\n\x1a\n":
            return int.from_bytes(content[16:20], "big"), int.from_bytes(content[20:24], "big")
        if content[:6] in (b"GIF87a", b"GIF89a"):
            return int.from_bytes(content[6:8], "little"), int.from_bytes(content[8:10], "little")
        if content[:3] == b"\xff\xd8\xff":
            pos = 2
            while pos + 9 < len(content):
                if content[pos] != 0xFF:
                    pos += 1
                    continue
                marker = content[pos + 1]
                length = int.from_bytes(content[pos + 2:pos + 4], "big")
                if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                    return int.from_bytes(content[pos + 7:pos + 9], "big"), int.from_bytes(content[pos + 5:pos + 7], "big")
                pos += 2 + length
    except (IndexError, ValueError):
        return None
    return None


# --------------------------------------------------------------------------- text


def _decode(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-16") if content[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig",):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


# --------------------------------------------------------------------------- pdf


_PDF_PAGE_LIMIT = 400


def _pdf_text(content: bytes) -> tuple[str, dict[str, Any]]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:  # noqa: BLE001
            raise ValueError("the PDF is password-protected") from exc
    pages: list[str] = []
    empty = 0
    total = len(reader.pages)
    for number, page in enumerate(reader.pages, start=1):
        if number > _PDF_PAGE_LIMIT:
            pages.append(f"--- Pages {number} to {total} not read: this tool reads the first {_PDF_PAGE_LIMIT} pages of a "
                         "PDF; include_base64=true returns the whole file ---")
            break
        try:
            text = (page.extract_text() or "").strip()
        except Exception:  # noqa: BLE001 - one unreadable page must not hide the others
            text = ""
        if not text:
            empty += 1
        pages.append(f"--- Page {number} of {len(reader.pages)} ---\n{text}")
    info: dict[str, Any] = {"pages": len(reader.pages)}
    if empty:
        info["pages_without_text"] = empty
    fields = _pdf_form_fields(reader)
    body = "\n\n".join(pages)
    if fields:
        info["form_fields"] = len(fields)
        body += "\n\n--- Form fields ---\n" + "\n".join(f"{name}: {value}" for name, value in fields)
    return body, info


def _pdf_form_fields(reader: Any) -> list[tuple[str, str]]:
    try:
        raw = reader.get_fields() or {}
    except Exception:  # noqa: BLE001
        return []
    out: list[tuple[str, str]] = []
    for name, field in raw.items():
        value = field.get("/V") if hasattr(field, "get") else None
        if value is not None and str(value).strip() != "":
            out.append((str(name), str(value)))
    return out


# --------------------------------------------------------------------------- xlsx


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        return repr(round(value, 10)).removesuffix(".0") if value == value else ""
    if isinstance(value, datetime):
        return value.isoformat(sep=" ") if (value.hour or value.minute or value.second) else value.date().isoformat()
    if isinstance(value, (date, time)):
        return value.isoformat()
    return str(value).replace("\r\n", "\n").replace("\n", " / ").replace("\t", " ")


_XLSX_CELL_BUDGET = 2_000_000  # cells read across the workbook before the text is cut
_XLSX_TEXT_BUDGET = 3_000_000  # characters of text before the text is cut


def _xlsx_text(content: bytes) -> tuple[str, dict[str, Any]]:
    """Every sheet as rows of tab-separated cells, read in streaming (read-only) mode.

    The sheets' declared dimensions are ignored: workbooks in this mailbox declare ranges such as
    A1:XFD1000 (16,384 columns) where only a few columns hold data, and materialising that range
    would take gigabytes. Rows are read as the file stores them, empty trailing cells dropped, and
    the workbook is cut (and says so) after ``_XLSX_CELL_BUDGET`` cells or ``_XLSX_TEXT_BUDGET``
    characters.
    """
    from openpyxl import load_workbook

    formulas = load_workbook(io.BytesIO(content), read_only=True, data_only=False)
    try:
        values = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception:  # noqa: BLE001
        values = None
    parts: list[str] = []
    sheets: list[dict[str, Any]] = []
    uncached = 0
    cells_read = 0
    chars = 0
    cut = False
    for sheet in formulas.worksheets:
        if cut:
            sheets.append({"name": sheet.title, "rows": None, "note": "not read: the text limit was reached"})
            continue
        declared = sheet.calculate_dimension() if hasattr(sheet, "calculate_dimension") else ""
        sheet.reset_dimensions()
        cached_sheet = values[sheet.title] if values is not None and sheet.title in values.sheetnames else None
        if cached_sheet is not None:
            cached_sheet.reset_dimensions()
        cached_rows = cached_sheet.iter_rows(values_only=True) if cached_sheet is not None else None
        rows: list[str] = []
        formula_cells = 0
        for row in sheet.iter_rows(values_only=True):
            cached_row = next(cached_rows, None) if cached_rows is not None else None
            cells_read += len(row)
            cells: list[str] = []
            for index, raw in enumerate(row):
                if isinstance(raw, str) and raw.startswith("="):
                    formula_cells += 1
                    computed = cached_row[index] if cached_row is not None and index < len(cached_row) else None
                    if computed is None:
                        uncached += 1
                        cells.append(raw)
                    else:
                        cells.append(f"{_cell_text(computed)} [{raw}]")
                else:
                    cells.append(_cell_text(raw))
            while cells and cells[-1] == "":
                cells.pop()
            line = "\t".join(cells)
            rows.append(line)
            chars += len(line) + 1
            if cells_read > _XLSX_CELL_BUDGET or chars > _XLSX_TEXT_BUDGET:
                cut = True
                break
        while rows and rows[-1] == "":
            rows.pop()
        state = getattr(sheet, "sheet_state", "visible")
        shown_state = "" if state == "visible" else f" ({state})"
        header = f"--- Sheet '{sheet.title}'{shown_state}: {len(rows)} rows (declared range {declared}) ---"
        parts.append(header + "\n" + "\n".join(rows))
        entry: dict[str, Any] = {"name": sheet.title, "rows": len(rows), "declared_range": declared,
                                 "formula_cells": formula_cells}
        if cut:
            entry["note"] = "cut here: the workbook's text limit was reached"
        sheets.append(entry)
    formulas.close()
    if values is not None:
        values.close()
    info: dict[str, Any] = {"sheets": sheets, "cell_separator": "tab"}
    if uncached:
        info["note"] = (
            f"{uncached} formula cell(s) have no stored result (the workbook was never recalculated); "
            "their formula text is shown instead of a value."
        )
    if cut:
        info["truncated"] = (
            f"The workbook is larger than this tool reads ({_XLSX_CELL_BUDGET} cells / {_XLSX_TEXT_BUDGET} characters); "
            "the text stops where it says so. include_base64=true returns the whole file."
        )
    return "\n\n".join(parts), info


# --------------------------------------------------------------------------- docx


def _docx_paragraph(node: ElementTree.Element) -> str:
    pieces: list[str] = []
    for item in node.iter():
        if item.tag == f"{_W}t":
            pieces.append(item.text or "")
        elif item.tag == f"{_W}tab":
            pieces.append("\t")
        elif item.tag in (f"{_W}br", f"{_W}cr"):
            pieces.append("\n")
    text = "".join(pieces).strip()
    style = node.find(f"{_W}pPr/{_W}pStyle")
    name = (style.get(f"{_W}val") or "") if style is not None else ""
    match = re.fullmatch(r"[Hh]eading\s*(\d)", name)
    if text and match:
        return "#" * int(match.group(1)) + " " + text
    if text and name.lower() == "title":
        return "# " + text
    if text and node.find(f"{_W}pPr/{_W}numPr") is not None:
        return "- " + text
    return text


def _docx_table(node: ElementTree.Element) -> str:
    rows: list[str] = []
    for row in node.findall(f"{_W}tr"):
        cells = []
        for cell in row.findall(f"{_W}tc"):
            cells.append(" / ".join(t for t in (_docx_paragraph(p) for p in cell.iter(f"{_W}p")) if t))
        rows.append(" | ".join(cells))
    return "\n".join(rows)


def _docx_part(archive: zipfile.ZipFile, name: str) -> tuple[list[str], int]:
    """Paragraph / table blocks of one part of the document, in order, and its table count."""
    root = ElementTree.fromstring(archive.read(name))  # noqa: S314 - bytes from the app's own backend
    body = root.find(f"{_W}body")
    blocks: list[str] = []
    tables = 0
    for child in (body if body is not None else root):
        if child.tag == f"{_W}p":
            blocks.append(_docx_paragraph(child))
        elif child.tag == f"{_W}tbl":
            tables += 1
            blocks.append(_docx_table(child))
    return blocks, tables


def _docx_text(content: bytes) -> tuple[str, dict[str, Any]]:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        names = set(archive.namelist())
        if "word/document.xml" not in names:
            raise ValueError("word/document.xml is missing")
        blocks, tables = _docx_part(archive, "word/document.xml")
        extra: list[str] = []
        pattern = r"word/(header|footer|footnotes|endnotes|comments)\d*\.xml"
        for name in sorted(n for n in names if re.fullmatch(pattern, n)):
            texts = [t for t in _docx_part(archive, name)[0] if t]
            if texts:
                extra.append(f"--- {name.split('/')[-1].removesuffix('.xml')} ---\n" + "\n".join(texts))
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(blocks)).strip()
    info = {"paragraphs": sum(1 for b in blocks if b) - tables, "tables": tables}
    return "\n\n".join([text, *extra]) if extra else text, info


# --------------------------------------------------------------------------- entry point


def extract_text(filename: str, mime_type: str, content: bytes) -> tuple[str | None, str, dict[str, Any]]:
    """``(text or None, kind, details)`` for an attachment.

    ``text`` is ``None`` for images and for binary files no reader understands; when a
    document cannot be parsed ``details["extraction_error"]`` says why.
    """
    kind = kind_of(filename, mime_type, content)
    details: dict[str, Any] = {}
    try:
        if kind == "text":
            text = _decode(content)
            if extension(filename) in ("csv", "tsv") or "csv" in (mime_type or ""):
                try:
                    dialect_rows = list(csv.reader(io.StringIO(text), delimiter="\t" if extension(filename) == "tsv" else ","))
                    details = {"rows": len(dialect_rows), "columns": max((len(r) for r in dialect_rows), default=0)}
                except csv.Error:
                    details = {}
            return text, kind, details
        if kind == "pdf":
            text, details = _pdf_text(content)
            return text, kind, details
        if kind == "spreadsheet":
            text, details = _xlsx_text(content)
            return text, kind, details
        if kind == "document":
            text, details = _docx_text(content)
            return text, kind, details
    except Exception as exc:  # noqa: BLE001 - a damaged file is reported, the bytes stay available
        return None, kind, {"extraction_error": f"{type(exc).__name__}: {exc}"[:300]}
    if kind == "image":
        size = image_size(content)
        if size:
            details = {"width": size[0], "height": size[1]}
    return None, kind, details
