"""Turn an attachment's bytes into something an agent can read.

The app shows an attachment as a picture, a first-page preview or a download.
An agent cannot look at a download, so the readable form is produced here from
the very bytes the app serves: the text of a PDF, the cells of a spreadsheet,
the paragraphs of a Word document, the text of a text file. Nothing is guessed:
what cannot be read is reported as such, with the bytes still available.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import io
import zipfile
from typing import Any, Optional
from xml.etree import ElementTree

_IMAGE_MAGIC: tuple[tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
    (b"BM", "image/bmp"),
)
_TEXT_MIMES = {
    "application/json", "application/xml", "application/csv", "application/x-ndjson",
    "application/yaml", "application/x-yaml", "application/javascript", "application/sql",
}
_TEXT_EXTENSIONS = {
    "txt", "csv", "tsv", "json", "xml", "md", "log", "html", "htm", "yaml", "yml", "ini", "sql",
}
_WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _extension(file_name: Optional[str]) -> str:
    name = (file_name or "").rsplit("/", 1)[-1]
    return name.rsplit(".", 1)[1].lower() if "." in name else ""


def sniff(data: bytes, mimetype: Optional[str], file_name: Optional[str]) -> tuple[str, str]:
    """(kind, content type) from the bytes themselves, falling back to the declared type.

    kind is one of 'image', 'pdf', 'spreadsheet', 'word', 'text', 'audio',
    'video', 'binary'.
    """
    declared = (mimetype or "").split(";")[0].strip().lower()
    ext = _extension(file_name)
    for magic, mime in _IMAGE_MAGIC:
        if data.startswith(magic):
            return "image", mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image", "image/webp"
    if data[:1024].lstrip().startswith(b"%PDF-"):
        return "pdf", "application/pdf"
    if data[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                names = set(archive.namelist())
        except zipfile.BadZipFile:
            names = set()
        if "xl/workbook.xml" in names:
            return "spreadsheet", (
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
        if "word/document.xml" in names:
            return "word", (
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            )
        return "binary", declared or "application/zip"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio", "audio/wav"
    if declared.startswith("audio/") or data[:3] == b"ID3" or data[:4] == b"OggS":
        return "audio", declared or "audio/mpeg"
    if declared.startswith("video/") or data[4:8] == b"ftyp":
        return "video", declared or "video/mp4"
    if declared.startswith("image/"):
        return "image", declared
    if declared.startswith("text/") or declared in _TEXT_MIMES or ext in _TEXT_EXTENSIONS:
        return "text", declared or "text/plain"
    if b"\x00" not in data[:4096]:
        try:
            data[:4096].decode("utf-8")
            return "text", declared or "text/plain"
        except UnicodeDecodeError:
            pass
    return "binary", declared or "application/octet-stream"


def image_size(data: bytes) -> tuple[Optional[int], Optional[int]]:
    """(width, height) of a PNG, GIF or JPEG, read from its header."""
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data[:6] in (b"GIF87a", b"GIF89a") and len(data) >= 10:
        return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
    if data.startswith(b"\xff\xd8"):
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB):
                return (
                    int.from_bytes(data[i + 7:i + 9], "big"),
                    int.from_bytes(data[i + 5:i + 7], "big"),
                )
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return None, None


class NoImageLibrary(Exception):
    """This installation has no image library, so a picture cannot be scaled or re-encoded."""


def smaller_copy(data: bytes, max_side: int) -> Optional[tuple[bytes, int, int]]:
    """A JPEG copy of a picture for reading it at a lower cost: (bytes, width, height).

    A picture whose longer side exceeds ``max_side`` is scaled down to it. One
    that already fits is only re-encoded, and then the copy is used only if it
    is smaller than the file (a photo stored as PNG shrinks about tenfold; a
    small screenshot does not, and ``None`` is returned). ``None`` also for an
    animated picture or one that cannot be decoded. Raises ``NoImageLibrary``
    when the image library is not installed.
    """
    try:
        from PIL import Image, ImageOps
    except ImportError as exc:
        raise NoImageLibrary from exc
    try:
        with Image.open(io.BytesIO(data)) as image:
            if getattr(image, "is_animated", False):
                return None
            upright = ImageOps.exif_transpose(image) or image
            layered = upright.convert("RGBA")
            picture = Image.new("RGB", layered.size, (255, 255, 255))
            picture.paste(layered, mask=layered.getchannel("A"))
        scaled = max(picture.size) > max_side
        if scaled:
            picture.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        picture.save(out, "JPEG", quality=80, optimize=True)
    except Exception:  # noqa: BLE001 - a picture that cannot be decoded is returned as it is
        return None
    copy = out.getvalue()
    if not scaled and len(copy) >= len(data):
        return None
    return copy, picture.width, picture.height


class _Budget:
    """Character budget shared by everything one call returns."""

    def __init__(self, limit: int) -> None:
        self.left = limit
        self.truncated = False

    def take(self, text: str) -> str:
        if len(text) <= self.left:
            self.left -= len(text)
            return text
        self.truncated = True
        kept, self.left = text[: self.left], 0
        return kept


def _pdf(data: bytes, budget: _Budget) -> dict[str, Any]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:  # noqa: BLE001 - any failure means "cannot read"
            return {"readable": False, "note": f"The PDF is encrypted and could not be opened ({exc})."}
    pages: list[dict[str, Any]] = []
    has_text = False
    for number, page in enumerate(reader.pages, start=1):
        try:
            text = (page.extract_text() or "").strip()
        except Exception:  # noqa: BLE001 - one broken page must not hide the others
            text = ""
        has_text = has_text or bool(text)
        if budget.left > 0 or not text:
            pages.append({"page": number, "text": budget.take(text)})
    out: dict[str, Any] = {
        "readable": has_text, "page_count": len(reader.pages), "has_text": has_text, "pages": pages,
    }
    if not has_text:
        out["note"] = (
            "This PDF has no text layer (a scan or a picture). The first-page preview image, "
            "when the app has one, is returned with this result."
        )
    return out


def _cell(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (_dt.datetime, _dt.date, _dt.time)):
        return value.isoformat()
    if isinstance(value, _dt.timedelta):
        return str(value)
    return str(value)


def _spreadsheet(data: bytes, budget: _Budget) -> dict[str, Any]:
    from openpyxl import load_workbook

    values = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    formulas = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
    sheets: list[dict[str, Any]] = []
    try:
        for name in values.sheetnames:
            sheet, twin = values[name], formulas[name]
            rows: list[list[Any]] = []
            formula_cells: dict[str, str] = {}
            total = 0
            for value_row, formula_row in zip(sheet.iter_rows(), twin.iter_rows()):
                cells: list[Any] = []
                for value_cell, formula_cell in zip(value_row, formula_row):
                    value = _cell(value_cell.value)
                    raw = formula_cell.value
                    if isinstance(raw, str) and raw.startswith("="):
                        coordinate = getattr(formula_cell, "coordinate", None)
                        if coordinate and budget.left > 0:
                            formula_cells[coordinate] = raw
                        if value is None:
                            value = raw
                    cells.append(value)
                while cells and cells[-1] in (None, ""):
                    cells.pop()
                total += 1
                if budget.left <= 0:
                    budget.truncated = True
                    continue
                cost = sum(len(str(c)) + 2 for c in cells) + 2
                if cost > budget.left:
                    budget.left, budget.truncated = 0, True
                    continue
                budget.left -= cost
                rows.append(cells)
            while rows and not rows[-1]:
                rows.pop()
                total -= 1
            entry: dict[str, Any] = {
                "name": name, "row_count": total, "rows_returned": len(rows), "rows": rows,
            }
            if formula_cells:
                entry["formulas"] = formula_cells
            sheets.append(entry)
    finally:
        values.close()
        formulas.close()
    return {"readable": True, "sheet_count": len(sheets), "sheets": sheets}


def _word(data: bytes, budget: _Budget) -> dict[str, Any]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    paragraphs: list[str] = []
    for paragraph in root.iter(f"{_WORD_NS}p"):
        parts: list[str] = []
        for node in paragraph.iter():
            if node.tag == f"{_WORD_NS}t":
                parts.append(node.text or "")
            elif node.tag == f"{_WORD_NS}tab":
                parts.append("\t")
            elif node.tag in (f"{_WORD_NS}br", f"{_WORD_NS}cr"):
                parts.append("\n")
        paragraphs.append("".join(parts))
    return {"readable": True, "text": budget.take("\n".join(paragraphs).strip())}


def _text(data: bytes, budget: _Budget) -> dict[str, Any]:
    for encoding in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            return {"readable": True, "text": budget.take(data.decode(encoding))}
        except UnicodeError:
            continue
    return {"readable": False, "note": "The file could not be decoded as text."}


def read(data: bytes, kind: str, max_chars: int) -> dict[str, Any]:
    """The readable content of an attachment of the given kind (see ``sniff``).

    Always has ``readable``; a file that cannot be turned into text carries a
    ``note`` saying why. ``truncated`` is set when ``max_chars`` cut it short.
    """
    budget = _Budget(max_chars)
    try:
        if kind == "pdf":
            out = _pdf(data, budget)
        elif kind == "spreadsheet":
            out = _spreadsheet(data, budget)
        elif kind == "word":
            out = _word(data, budget)
        elif kind == "text":
            out = _text(data, budget)
        elif kind == "image":
            out = {"readable": True}
        else:
            out = {
                "readable": False,
                "note": (
                    f"This is {'an' if kind[0] in 'aeiou' else 'a'} {kind} file: there is no text "
                    "to show; get_message_attachment returns its bytes."
                ),
            }
    except Exception as exc:  # noqa: BLE001 - a damaged file is reported, not raised
        out = {
            "readable": False,
            "note": (
                f"The file could not be parsed as a {kind} ({type(exc).__name__}: {exc}); "
                "get_message_attachment returns its bytes."
            ),
        }
    out["truncated"] = budget.truncated
    return out
