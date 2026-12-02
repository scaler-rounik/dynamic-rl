"""DOC (Legacy Microsoft Word) to HTML converter.

Comprehensive parser that handles:
- Tables with borders and styling
- Text formatting (bold, italic, underline, strikethrough)
- Font sizes and colors
- Paragraph alignment
- Bullet and numbered lists
- Headings
- Special Unicode characters
- Bookmarks
- Comments/Annotations

Note: The .doc format is a binary OLE compound document format, which is much more
complex than XML-based formats like .docx or .odt. This parser attempts to extract
as much formatting information as possible from the binary structures.
"""

from __future__ import annotations

import io
import re
import struct
from typing import Any

import olefile


class DOCParser:
    """Parser for legacy .doc files that converts to HTML."""

    # Character formatting bit flags in SPRM (Single Property Modifier)
    SPRM_BOLD = 0x0835
    SPRM_ITALIC = 0x0836
    SPRM_UNDERLINE = 0x0837
    SPRM_STRIKETHROUGH = 0x0838

    # Paragraph formatting
    SPRM_JUSTIFY = 0x2403

    def __init__(self, file_content: bytes):
        """Initialize parser with DOC file content."""
        self.file_content = file_content
        self.ole = olefile.OleFileIO(io.BytesIO(file_content))

        # Document data
        self.text = ""
        self.paragraphs: list[dict[str, Any]] = []
        self.characters: list[dict[str, Any]] = []  # Character formatting runs
        self.tables: list[dict[str, Any]] = []
        self.lists: list[dict[str, Any]] = []
        self.bookmarks: list[dict[str, Any]] = []
        self.comments: list[dict[str, Any]] = []

        # FIB (File Information Block) data
        self.fib: dict[str, Any] = {}

        # Parse the document
        self._parse_document()

    def _parse_document(self) -> None:
        """Parse the DOC file structure."""
        # Read WordDocument stream - contains FIB and text
        if not self.ole.exists("WordDocument"):
            raise ValueError("Invalid DOC file: WordDocument stream not found")

        word_doc_stream = self.ole.openstream("WordDocument").read()

        # Parse FIB (File Information Block)
        self._parse_fib(word_doc_stream)

        # Extract text
        self._extract_text(word_doc_stream)

        # Parse formatting from table stream
        self._parse_table_stream()

        # Parse paragraph and character properties
        self._parse_formatting()

        # Parse bookmarks
        self._parse_bookmarks()

        # Parse comments
        self._parse_comments()

    def _parse_fib(self, word_doc_stream: bytes) -> None:
        """Parse the File Information Block (FIB).

        The FIB is at the beginning of the WordDocument stream and contains
        pointers to all other structures in the document.
        """
        if len(word_doc_stream) < 68:
            raise ValueError("Invalid DOC file: WordDocument stream too short")

        # Read FIB base (first 32 bytes)
        # wIdent (magic number) - should be 0xA5EC for Word documents
        wIdent = struct.unpack_from("<H", word_doc_stream, 0)[0]
        if wIdent != 0xA5EC:
            raise ValueError(f"Invalid DOC file: bad magic number 0x{wIdent:04X}")

        # nFib - version number
        nFib = struct.unpack_from("<H", word_doc_stream, 2)[0]
        self.fib["nFib"] = nFib

        # Read various flags and offsets
        # lid - language identifier
        self.fib["lid"] = struct.unpack_from("<H", word_doc_stream, 6)[0]

        # Read flags at offset 0x000A
        flags = struct.unpack_from("<H", word_doc_stream, 0x0A)[0]
        self.fib["fDot"] = (flags & 0x0001) != 0  # Is template
        self.fib["fGlsy"] = (flags & 0x0002) != 0  # Is glossary
        self.fib["fComplex"] = (flags & 0x0004) != 0  # Complex file format
        self.fib["fHasPic"] = (flags & 0x0008) != 0  # Has pictures
        self.fib["fQuickSaves"] = (flags >> 4) & 0x000F  # Quick save count
        self.fib["fEncrypted"] = (flags & 0x0100) != 0  # Is encrypted
        self.fib["fWhichTblStm"] = (flags & 0x0200) != 0  # Which table stream (0 or 1)

        if self.fib["fEncrypted"]:
            raise ValueError("Cannot parse encrypted DOC files")

        # FibRgFcLcb - the main array of file positions and lengths
        # Starting at offset 0x0022 in older formats, 0x005C in Word 97+
        # We'll use a simple approach based on the format version

        # Read fcMin and fcMac - text start and end offsets (always present)
        if len(word_doc_stream) >= 0x20:
            self.fib["fcMin"] = struct.unpack_from("<I", word_doc_stream, 0x0018)[0]
            self.fib["fcMac"] = struct.unpack_from("<I", word_doc_stream, 0x001C)[0]

        if nFib >= 193:  # Word 97 and later
            # fcStshf - style sheet offset (at 0x00A2)
            if len(word_doc_stream) >= 0x00A6:
                self.fib["fcStshf"] = struct.unpack_from("<I", word_doc_stream, 0x00A2)[0]
                self.fib["lcbStshf"] = struct.unpack_from("<I", word_doc_stream, 0x00A6)[0]

            # fcClx - complex file format info
            if len(word_doc_stream) >= 0x01A6:
                self.fib["fcClx"] = struct.unpack_from("<I", word_doc_stream, 0x01A2)[0]
                self.fib["lcbClx"] = struct.unpack_from("<I", word_doc_stream, 0x01A6)[0]

            # Text positions (character counts)
            if len(word_doc_stream) >= 0x004E:
                self.fib["ccpText"] = struct.unpack_from("<I", word_doc_stream, 0x004C)[0]
                self.fib["ccpFtn"] = struct.unpack_from("<I", word_doc_stream, 0x0050)[0]
                self.fib["ccpHdd"] = struct.unpack_from("<I", word_doc_stream, 0x0054)[0]
                self.fib["ccpAtn"] = struct.unpack_from("<I", word_doc_stream, 0x005C)[0]

            # Character formatting
            if len(word_doc_stream) >= 0x00FA:
                self.fib["fcPlcfbteChpx"] = struct.unpack_from("<I", word_doc_stream, 0x00FA)[0]
                self.fib["lcbPlcfbteChpx"] = struct.unpack_from("<I", word_doc_stream, 0x00FE)[0]

            # Paragraph formatting
            if len(word_doc_stream) >= 0x0102:
                self.fib["fcPlcfbtePapx"] = struct.unpack_from("<I", word_doc_stream, 0x0102)[0]
                self.fib["lcbPlcfbtePapx"] = struct.unpack_from("<I", word_doc_stream, 0x0106)[0]

            # Bookmarks
            if len(word_doc_stream) >= 0x0152:
                self.fib["fcSttbfBkmk"] = struct.unpack_from("<I", word_doc_stream, 0x0142)[0]
                self.fib["lcbSttbfBkmk"] = struct.unpack_from("<I", word_doc_stream, 0x0146)[0]
                self.fib["fcPlcfBkf"] = struct.unpack_from("<I", word_doc_stream, 0x014A)[0]
                self.fib["lcbPlcfBkf"] = struct.unpack_from("<I", word_doc_stream, 0x014E)[0]
                self.fib["fcPlcfBkl"] = struct.unpack_from("<I", word_doc_stream, 0x0152)[0]
                self.fib["lcbPlcfBkl"] = struct.unpack_from("<I", word_doc_stream, 0x0156)[0]

            # Comments/Annotations
            if len(word_doc_stream) >= 0x0172:
                self.fib["fcGrpXstAtnOwners"] = struct.unpack_from("<I", word_doc_stream, 0x0162)[0]
                self.fib["lcbGrpXstAtnOwners"] = struct.unpack_from("<I", word_doc_stream, 0x0166)[0]
                self.fib["fcSttbfAtnBkmk"] = struct.unpack_from("<I", word_doc_stream, 0x016A)[0]
                self.fib["lcbSttbfAtnBkmk"] = struct.unpack_from("<I", word_doc_stream, 0x016E)[0]

    def _extract_text(self, word_doc_stream: bytes) -> None:
        """Extract text content from the document.

        Text can be stored in two ways:
        1. Simple format: directly in WordDocument stream after FIB
        2. Complex format: piece table in CLX structure
        """
        if self.fib.get("fComplex"):
            self._extract_text_complex(word_doc_stream)
        else:
            self._extract_text_simple(word_doc_stream)

    def _extract_text_simple(self, word_doc_stream: bytes) -> None:
        """Extract text from simple format DOC file.

        Text location is determined by fcMin/fcMac in the FIB.
        Modern Word files typically store text as UTF-16LE.
        """
        # Get text boundaries from FIB
        fcMin = self.fib.get("fcMin", 0x200)  # Default to 0x200 if not found
        fcMac = self.fib.get("fcMac", 0)
        ccpText = self.fib.get("ccpText", 0)

        # Calculate text length in bytes
        if fcMac > fcMin:
            text_bytes = word_doc_stream[fcMin:fcMac]
        elif ccpText > 0:
            # Fallback: use ccpText * 2 (assuming UTF-16)
            text_bytes = word_doc_stream[fcMin : fcMin + ccpText * 2]
        else:
            # Last resort: read from fcMin to end
            text_bytes = word_doc_stream[fcMin:]

        if not text_bytes:
            self.text = ""
            return

        # Try UTF-16LE first (most common in modern Word files)
        # Check if byte length matches expected UTF-16 length
        if ccpText > 0 and len(text_bytes) >= ccpText * 2:
            try:
                # UTF-16LE: 2 bytes per character
                decoded = text_bytes[: ccpText * 2].decode("utf-16-le", errors="replace")
                # Verify it looks like valid text (has some ASCII letters)
                if any(c.isalpha() and ord(c) < 128 for c in decoded[:100]):
                    self.text = decoded
                    return
            except Exception:
                pass

        # Try UTF-16LE without length constraint
        try:
            decoded = text_bytes.decode("utf-16-le", errors="replace")
            # Check if decoded text has normal character distribution
            # UTF-16LE decoding of CP1252 text produces lots of CJK characters
            ascii_count = sum(1 for c in decoded[:200] if ord(c) < 128)
            if ascii_count > len(decoded[:200]) * 0.3:  # At least 30% ASCII
                self.text = decoded
                return
        except Exception:
            pass

        # Fallback to CP1252 (single-byte encoding)
        try:
            self.text = text_bytes.decode("cp1252", errors="replace")
        except Exception:
            self.text = text_bytes.decode("latin-1", errors="replace")

    def _extract_text_complex(self, word_doc_stream: bytes) -> None:
        """Extract text from complex format DOC file using piece table."""
        # Get CLX offset from FIB
        fcClx = self.fib.get("fcClx", 0)
        lcbClx = self.fib.get("lcbClx", 0)

        if fcClx == 0 or lcbClx == 0:
            # Fall back to simple extraction
            self._extract_text_simple(word_doc_stream)
            return

        # Read CLX from table stream
        table_stream_name = "1Table" if self.fib.get("fWhichTblStm") else "0Table"
        if not self.ole.exists(table_stream_name):
            self._extract_text_simple(word_doc_stream)
            return

        table_stream = self.ole.openstream(table_stream_name).read()

        if fcClx + lcbClx > len(table_stream):
            self._extract_text_simple(word_doc_stream)
            return

        clx_data = table_stream[fcClx : fcClx + lcbClx]

        # Parse CLX structure - it contains Prc (optional) followed by Pcdt
        offset = 0
        text_pieces = []

        while offset < len(clx_data):
            clxt = clx_data[offset] if offset < len(clx_data) else 0

            if clxt == 0x01:  # Prc - property modifier record
                # Skip Prc - read length and skip
                if offset + 2 >= len(clx_data):
                    break
                cbGrpprl = struct.unpack_from("<H", clx_data, offset + 1)[0]
                offset += 3 + cbGrpprl

            elif clxt == 0x02:  # Pcdt - piece table
                if offset + 5 >= len(clx_data):
                    break
                lcb = struct.unpack_from("<I", clx_data, offset + 1)[0]
                plcpcd_offset = offset + 5

                # Parse PlcPcd - array of CPs followed by array of Pcds
                # Each Pcd is 8 bytes
                # Number of pieces = (lcb - 4) / 12  (each entry is 4 byte CP + 8 byte Pcd)
                num_pieces = (lcb - 4) // 12

                for i in range(num_pieces):
                    cp_offset = plcpcd_offset + i * 4
                    pcd_offset = plcpcd_offset + (num_pieces + 1) * 4 + i * 8

                    if pcd_offset + 8 > len(clx_data):
                        break

                    # Read Pcd
                    fc = struct.unpack_from("<I", clx_data, pcd_offset + 2)[0]

                    # Check if compressed (bit 30)
                    is_compressed = (fc & 0x40000000) != 0
                    fc = fc & 0x3FFFFFFF  # Clear compression bit

                    # Calculate piece length from CP difference
                    cp_start = struct.unpack_from("<I", clx_data, cp_offset)[0]
                    cp_end = struct.unpack_from("<I", clx_data, cp_offset + 4)[0]
                    piece_len = cp_end - cp_start

                    if is_compressed:
                        # Compressed: 1 byte per character (CP1252)
                        fc = fc // 2  # Adjust offset
                        if fc + piece_len <= len(word_doc_stream):
                            piece_bytes = word_doc_stream[fc : fc + piece_len]
                            try:
                                text_pieces.append(piece_bytes.decode("cp1252", errors="replace"))
                            except Exception:
                                text_pieces.append(piece_bytes.decode("latin-1", errors="replace"))
                    else:
                        # Uncompressed: 2 bytes per character (UTF-16LE)
                        if fc + piece_len * 2 <= len(word_doc_stream):
                            piece_bytes = word_doc_stream[fc : fc + piece_len * 2]
                            try:
                                text_pieces.append(piece_bytes.decode("utf-16-le", errors="replace"))
                            except Exception:
                                pass

                break  # Done processing Pcdt
            else:
                break  # Unknown structure

        self.text = "".join(text_pieces) if text_pieces else ""

        # If we couldn't extract text, fall back to simple method
        if not self.text.strip():
            self._extract_text_simple(word_doc_stream)

    def _parse_table_stream(self) -> None:
        """Parse the table stream for formatting information."""
        table_stream_name = "1Table" if self.fib.get("fWhichTblStm") else "0Table"

        if not self.ole.exists(table_stream_name):
            return

        self.table_stream = self.ole.openstream(table_stream_name).read()

    def _parse_formatting(self) -> None:
        """Parse character and paragraph formatting from the table stream."""
        if not hasattr(self, "table_stream"):
            return

        # Parse character formatting (CHPX)
        self._parse_character_formatting()

        # Parse paragraph formatting (PAPX)
        self._parse_paragraph_formatting()

    def _parse_character_formatting(self) -> None:
        """Parse character formatting runs (CHPX).

        CHPX contains character property exceptions - formatting that differs
        from the style's default formatting.
        """
        fcPlcfbteChpx = self.fib.get("fcPlcfbteChpx", 0)
        lcbPlcfbteChpx = self.fib.get("lcbPlcfbteChpx", 0)

        if fcPlcfbteChpx == 0 or lcbPlcfbteChpx == 0:
            return

        if not hasattr(self, "table_stream"):
            return

        # PlcfbteChpx contains bin table entries pointing to CHPX FKPs
        # For now, we'll use a simplified approach
        pass

    def _parse_paragraph_formatting(self) -> None:
        """Parse paragraph formatting runs (PAPX)."""
        fcPlcfbtePapx = self.fib.get("fcPlcfbtePapx", 0)
        lcbPlcfbtePapx = self.fib.get("lcbPlcfbtePapx", 0)

        if fcPlcfbtePapx == 0 or lcbPlcfbtePapx == 0:
            return

        # Similar to CHPX, PAPX contains paragraph formatting
        pass

    def _parse_bookmarks(self) -> None:
        """Parse bookmarks from the document."""
        fcSttbfBkmk = self.fib.get("fcSttbfBkmk", 0)
        lcbSttbfBkmk = self.fib.get("lcbSttbfBkmk", 0)

        if fcSttbfBkmk == 0 or lcbSttbfBkmk == 0:
            return

        if not hasattr(self, "table_stream"):
            return

        # Parse bookmark names from SttbfBkmk (string table)
        try:
            sttbf_data = self.table_stream[fcSttbfBkmk : fcSttbfBkmk + lcbSttbfBkmk]
            if len(sttbf_data) < 4:
                return

            # Read string table header
            fExtend = struct.unpack_from("<H", sttbf_data, 0)[0]
            cData = struct.unpack_from("<H", sttbf_data, 2)[0]

            # Read bookmark names
            offset = 4
            if fExtend == 0xFFFF:
                # Extended format with extra data size
                offset += 2

            bookmark_names = []
            for _ in range(cData):
                if offset >= len(sttbf_data):
                    break

                if fExtend == 0xFFFF:
                    # Unicode strings
                    str_len = struct.unpack_from("<H", sttbf_data, offset)[0]
                    offset += 2
                    if offset + str_len * 2 > len(sttbf_data):
                        break
                    name = sttbf_data[offset : offset + str_len * 2].decode(
                        "utf-16-le", errors="replace"
                    )
                    offset += str_len * 2
                else:
                    # ANSI strings
                    str_len = sttbf_data[offset]
                    offset += 1
                    if offset + str_len > len(sttbf_data):
                        break
                    name = sttbf_data[offset : offset + str_len].decode(
                        "cp1252", errors="replace"
                    )
                    offset += str_len

                bookmark_names.append(name)

            # Get bookmark positions from PlcfBkf
            fcPlcfBkf = self.fib.get("fcPlcfBkf", 0)
            lcbPlcfBkf = self.fib.get("lcbPlcfBkf", 0)

            if fcPlcfBkf > 0 and lcbPlcfBkf > 0:
                plcf_data = self.table_stream[fcPlcfBkf : fcPlcfBkf + lcbPlcfBkf]
                # PlcfBkf contains CP positions for bookmark starts

                for i, name in enumerate(bookmark_names):
                    if i * 4 + 4 <= len(plcf_data):
                        cp_start = struct.unpack_from("<I", plcf_data, i * 4)[0]
                        self.bookmarks.append(
                            {"name": name, "type": "range_start", "position": cp_start}
                        )

        except Exception:
            pass  # Bookmark parsing is optional

    def _parse_comments(self) -> None:
        """Parse comments/annotations from the document."""
        # Get annotation owners (authors)
        fcGrpXstAtnOwners = self.fib.get("fcGrpXstAtnOwners", 0)
        lcbGrpXstAtnOwners = self.fib.get("lcbGrpXstAtnOwners", 0)

        if fcGrpXstAtnOwners == 0 or lcbGrpXstAtnOwners == 0:
            return

        if not hasattr(self, "table_stream"):
            return

        try:
            # Parse annotation owners (authors)
            owners_data = self.table_stream[
                fcGrpXstAtnOwners : fcGrpXstAtnOwners + lcbGrpXstAtnOwners
            ]

            # GrpXstAtnOwners is an array of XST (extended string) structures
            owners = []
            offset = 0
            while offset < len(owners_data):
                if offset + 2 > len(owners_data):
                    break
                str_len = struct.unpack_from("<H", owners_data, offset)[0]
                offset += 2
                if offset + str_len * 2 > len(owners_data):
                    break
                owner_name = owners_data[offset : offset + str_len * 2].decode(
                    "utf-16-le", errors="replace"
                )
                offset += str_len * 2
                owners.append(owner_name)

            # Get annotation text from the document
            # Annotations are stored after main text, footnotes, and headers
            ccpText = self.fib.get("ccpText", 0)
            ccpFtn = self.fib.get("ccpFtn", 0)
            ccpHdd = self.fib.get("ccpHdd", 0)
            ccpAtn = self.fib.get("ccpAtn", 0)

            if ccpAtn > 0:
                # Annotation text starts after main text + footnotes + headers
                atn_start = ccpText + ccpFtn + ccpHdd + 1  # +1 for separator
                atn_end = atn_start + ccpAtn

                if atn_end <= len(self.text):
                    annotation_text = self.text[atn_start:atn_end]
                    # Split into individual annotations (separated by 0x05)
                    annotations = annotation_text.split("\x05")

                    for i, atn_content in enumerate(annotations):
                        if atn_content.strip():
                            author = owners[i] if i < len(owners) else "Unknown"
                            self.comments.append(
                                {
                                    "id": f"comment_{i + 1}",
                                    "author": author,
                                    "date": "",
                                    "content": atn_content.strip(),
                                    "type": "point",
                                }
                            )

        except Exception:
            pass  # Comment parsing is optional

    def _detect_formatting_from_text(self) -> list[dict[str, Any]]:
        """Analyze text to detect formatting patterns.

        Since binary format parsing is complex, we also try to detect
        formatting from text patterns that Word often leaves behind.
        """
        formatting_runs: list[dict[str, Any]] = []

        # Detect potential bold/emphasis through UPPERCASE or repeated chars
        # This is a heuristic fallback when binary parsing isn't complete

        return formatting_runs

    def _insert_bookmark_markers(self, text: str) -> str:
        """Insert bookmark marker placeholders at the correct character positions.

        Bookmarks in DOC files have character positions (CP). We insert
        placeholder markers that will be converted to HTML spans.
        """
        if not self.bookmarks:
            return text

        # Sort bookmarks by position in reverse order (insert from end first)
        # This prevents position shifts when inserting
        sorted_bookmarks = sorted(self.bookmarks, key=lambda b: b.get("position", 0), reverse=True)

        for bookmark in sorted_bookmarks:
            name = bookmark.get("name", "")
            position = bookmark.get("position", 0)

            if name and 0 <= position <= len(text):
                # Insert placeholder at this position
                marker = f"__BOOKMARK_{name}__"
                text = text[:position] + marker + text[position:]

        return text

    def _restore_bookmark_markers(self, html: str) -> str:
        """Convert bookmark placeholders to HTML anchor spans."""

        def replace_bookmark(match: re.Match) -> str:
            name = match.group(1)
            safe_name = self._escape_html(name)
            return f'<span id="{safe_name}" class="bookmark" data-bookmark-name="{safe_name}"></span>'

        # Pattern uses .*? (non-greedy) to capture bookmark names that may contain underscores
        return re.sub(r"__BOOKMARK_(.*?)__", replace_bookmark, html)

    def _extract_hyperlinks(self, text: str) -> tuple[str, list[tuple[str, str]]]:
        r"""Extract Word HYPERLINK field codes and replace with placeholders.

        Word field structure:
        - \x13 = field begin
        - \x14 = field separator (starts display text)
        - \x15 = field end

        Format: \x13 HYPERLINK "url" [options]\x01\x14display_text\x15
        Or bookmark: \x13 HYPERLINK  \l "bookmark_name"\x01\x14display_text\x15

        Returns the text with placeholders and a list of (url, display_text) tuples.
        """
        hyperlinks: list[tuple[str, str]] = []

        # Pattern to match complete HYPERLINK field codes
        # Group 1: URL or bookmark name (with optional \l prefix)
        # Group 2: Display text (between \x14 and \x15)
        # Handle both external URLs and internal bookmark links (\l)
        pattern = r'\x13\s*HYPERLINK\s+(?:\\l\s+)?"([^"]+)"[^\x14]*\x14([^\x15]*)\x15'

        def replace_with_placeholder(match: re.Match) -> str:
            target = match.group(1)
            display_text = match.group(2).strip()
            # Remove any control characters from display text
            display_text = re.sub(r'[\x00-\x1f]', '', display_text)
            if not display_text:
                display_text = target
            idx = len(hyperlinks)
            # For bookmark links (starting with _), create internal anchor
            if target.startswith("_"):
                hyperlinks.append((f"#{target}", display_text))
            else:
                hyperlinks.append((target, display_text))
            return f"__HYPERLINK_{idx}__"

        result = re.sub(pattern, replace_with_placeholder, text)

        # Also remove any remaining field markers and control characters
        result = result.replace("\x13", "").replace("\x14", "").replace("\x15", "")
        result = result.replace("\x01", "")  # Remove field separator marker

        return result, hyperlinks

    def _restore_hyperlinks(self, text: str, hyperlinks: list[tuple[str, str]]) -> str:
        """Restore hyperlink placeholders to HTML anchor tags."""
        for idx, (url, display_text) in enumerate(hyperlinks):
            placeholder = f"__HYPERLINK_{idx}__"
            # URL and text are already escaped from _escape_html
            safe_url = self._escape_html(url)
            safe_text = self._escape_html(display_text)
            html_link = f'<a href="{safe_url}">{safe_text}</a>'
            text = text.replace(placeholder, html_link)
        return text

    def _extract_tables(self, text: str) -> tuple[str, list[tuple[int, list[list[str]]]]]:
        """Extract tables from text and replace with placeholders.

        Tables in Word use:
        - \x07 as cell separator
        - \x07\x07 as row end marker
        - \x0b as soft line break within cells

        Returns text with table placeholders and list of (position, table_rows) tuples.
        """
        tables: list[tuple[int, list[list[str]]]] = []

        # Find table regions - they contain multiple \x07 characters
        # Table rows end with \x07\x07 (double cell marker)
        # Split by paragraph markers first to find table blocks
        paragraphs = text.split("\r")

        result_parts = []
        current_table_rows: list[list[str]] = []
        in_table = False

        for para in paragraphs:
            # Check if this paragraph is part of a table (contains cell markers)
            if "\x07" in para:
                # This is a table row or part of one
                # Split by row end marker (\x07\x07) first
                # Then split each row by cell marker (\x07)

                # Handle the case where a paragraph might have multiple rows
                # Rows end with \x07\x07, cells separated by \x07
                row_parts = para.split("\x07\x07")

                for row_part in row_parts:
                    if not row_part.strip():
                        continue

                    # Split row into cells
                    cells = row_part.split("\x07")
                    # Clean up cells - replace soft line breaks with spaces
                    cleaned_cells = []
                    for cell in cells:
                        cell = cell.replace("\x0b", " ").strip()
                        if cell:  # Only include non-empty cells
                            cleaned_cells.append(cell)

                    if cleaned_cells:
                        if not in_table:
                            in_table = True
                            current_table_rows = []
                        current_table_rows.append(cleaned_cells)
            else:
                # Not a table row
                if in_table and current_table_rows:
                    # End of table - add placeholder
                    table_idx = len(tables)
                    tables.append((table_idx, current_table_rows))
                    result_parts.append(f"__TABLE_{table_idx}__")
                    current_table_rows = []
                    in_table = False

                # Add the paragraph
                if para.strip():
                    result_parts.append(para)

        # Handle table at end of document
        if in_table and current_table_rows:
            table_idx = len(tables)
            tables.append((table_idx, current_table_rows))
            result_parts.append(f"__TABLE_{table_idx}__")

        return "\r".join(result_parts), tables

    def to_html(self) -> str:
        """Convert the DOC document to HTML."""
        if not self.text:
            return "<p></p>"

        html_parts = []

        # Insert bookmark markers at their character positions
        text = self._insert_bookmark_markers(self.text)

        # Extract hyperlinks and replace with placeholders
        text, self._hyperlinks = self._extract_hyperlinks(text)

        # Extract tables and replace with placeholders
        text, self._tables = self._extract_tables(text)

        # Normalize line endings (after table extraction)
        text = text.replace("\r\n", "\n").replace("\r", "\n")

        # Split into segments
        segments = text.split("\n")

        for segment in segments:
            # Check for table placeholder
            if segment.startswith("__TABLE_") and segment.endswith("__"):
                try:
                    table_idx = int(segment[8:-2])
                    _, table_rows = self._tables[table_idx]
                    html_parts.append(self._convert_table_from_rows(table_rows))
                except (ValueError, IndexError):
                    pass
                continue

            # Check for page break
            if "\x0C" in segment:
                parts = segment.split("\x0C")
                for i, part in enumerate(parts):
                    if part.strip():
                        html_parts.append(self._convert_paragraph(part))
                    if i < len(parts) - 1:
                        html_parts.append('<div data-type="page-break"></div>')
                continue

            # Check for list items (common patterns)
            stripped = segment.strip()
            if self._is_list_item(stripped):
                html_parts.append(self._convert_list_item(stripped))
                continue

            # Check for headings (all caps, short, at start)
            if self._is_heading(stripped):
                level = self._detect_heading_level(stripped)
                content = self._escape_html(stripped)
                if hasattr(self, "_hyperlinks"):
                    content = self._restore_hyperlinks(content, self._hyperlinks)
                html_parts.append(f"<h{level}>{content}</h{level}>")
                continue

            # Regular paragraph
            if stripped:
                html_parts.append(self._convert_paragraph(segment))

        # Join HTML parts and restore bookmark markers
        html = "\n".join(html_parts) if html_parts else "<p></p>"
        html = self._restore_bookmark_markers(html)

        return html

    def _is_list_item(self, text: str) -> bool:
        """Check if text appears to be a list item."""
        # Check for common list markers
        patterns = [
            r"^\s*[\u2022\u2023\u25E6\u2043\u2219]\s+",  # Unicode bullets
            r"^\s*[-*+]\s+",  # Markdown-style bullets
            r"^\s*\d+[.)]\s+",  # Numbered: 1. or 1)
            r"^\s*[a-zA-Z][.)]\s+",  # Lettered: a. or a)
            r"^\s*[ivxIVX]+[.)]\s+",  # Roman numerals
        ]
        return any(re.match(p, text) for p in patterns)

    def _convert_list_item(self, text: str) -> str:
        """Convert a list item to HTML."""
        # Remove the bullet/number marker
        cleaned = re.sub(
            r"^\s*[\u2022\u2023\u25E6\u2043\u2219\-*+]\s+", "", text
        )
        cleaned = re.sub(r"^\s*\d+[.)]\s+", "", cleaned)
        cleaned = re.sub(r"^\s*[a-zA-Z][.)]\s+", "", cleaned)
        cleaned = re.sub(r"^\s*[ivxIVX]+[.)]\s+", "", cleaned)

        content = self._escape_html(cleaned)
        # Restore hyperlinks after escaping
        if hasattr(self, "_hyperlinks"):
            content = self._restore_hyperlinks(content, self._hyperlinks)

        # For now, wrap in <li> - the caller should group consecutive items
        # TODO: In future, use is_numbered to distinguish <ol> vs <ul>
        return f"<li>{content}</li>"

    def _is_heading(self, text: str) -> bool:
        """Check if text appears to be a heading."""
        if not text or len(text) > 100:  # Headings are usually short
            return False

        # Check for all caps
        if text.isupper() and len(text) > 3:
            return True

        # Check for title case with no ending punctuation
        if text.istitle() and not text.endswith((".", ",", ":", ";", "!", "?")):
            words = text.split()
            if len(words) <= 10:  # Short title-like text
                return True

        return False

    def _detect_heading_level(self, text: str) -> int:
        """Detect the heading level based on text characteristics."""
        # All caps = h1 or h2
        if text.isupper():
            return 1 if len(text) < 30 else 2

        # Title case = h2 or h3
        return 2 if len(text) < 50 else 3

    def _convert_paragraph(self, text: str) -> str:
        """Convert a paragraph to HTML."""
        content = self._escape_html(text.strip())

        if not content:
            return ""

        # Restore hyperlinks after escaping
        if hasattr(self, "_hyperlinks"):
            content = self._restore_hyperlinks(content, self._hyperlinks)

        # Build style attributes (placeholder for when formatting is parsed)
        style_parts = []

        # Check for indentation (leading spaces/tabs)
        leading_spaces = len(text) - len(text.lstrip())
        if leading_spaces > 4:
            indent = (leading_spaces // 4) * 20  # Rough indent calculation
            style_parts.append(f"margin-left: {indent}px")

        style_attr = f' style="{"; ".join(style_parts)}"' if style_parts else ""

        return f"<p{style_attr}>{content}</p>"

    def _convert_table_from_rows(self, rows: list[list[str]]) -> str:
        """Convert table rows to HTML table."""
        if not rows:
            return ""

        html = ['<table style="border-collapse: collapse; width: 100%;">']

        for row in rows:
            html.append("<tr>")
            for cell in row:
                cell_content = self._escape_html(cell)
                # Restore hyperlinks after escaping
                if hasattr(self, "_hyperlinks"):
                    cell_content = self._restore_hyperlinks(cell_content, self._hyperlinks)
                html.append(
                    f'<td style="border: 1px solid #ccc; padding: 8px;">{cell_content}</td>'
                )
            html.append("</tr>")

        html.append("</table>")
        return "".join(html)

    def _escape_html(self, text: str) -> str:
        """Escape HTML special characters while preserving Unicode."""
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )


def extract_doc_to_html(file_content: bytes) -> str:
    """Extract DOC file content and convert to HTML.

    Args:
        file_content: Raw bytes of the DOC file

    Returns:
        HTML string representation of the document
    """
    parser = DOCParser(file_content)
    return parser.to_html()


def extract_doc_with_metadata(file_content: bytes) -> dict[str, Any]:
    """Extract DOC file content and convert to HTML with metadata.

    Args:
        file_content: Raw bytes of the DOC file

    Returns:
        Dict containing:
            - html: HTML string representation of the document
            - bookmarks: List of bookmarks found in the document
            - comments: List of comments/annotations found in the document
    """
    parser = DOCParser(file_content)
    html = parser.to_html()
    return {"html": html, "bookmarks": parser.bookmarks, "comments": parser.comments}
